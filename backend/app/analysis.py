"""Analysis pipeline: file checks + text + document rules + manipulation screening.

Accepts photos/scans (JPEG, PNG, WEBP, HEIC), PDFs and Word (.docx) files.

Everything happens in memory. Nothing is written to disk or logged.
"""
from __future__ import annotations

import base64
import io
import uuid
from datetime import date, datetime, timezone

from PIL import Image

from . import (
    bank_statement, business, classify, documents, explainer, forensics, identity_check, links, manipulation, ocr,
    rules, scoring, threat_intel,
)
from .models import (
    AnalysisResult, DetectionReport, DocumentType, ElaReport, Finding, IntelResult, LinkCheck, OcrReport, PagePreview,
    LinkSource, QualityReport, ThreatIntelReport,
)

MIN_SIDE = 500
MIN_SHARPNESS = 40.0
MIN_BRIGHTNESS = 55.0
MAX_GLARE = 0.015  # largest blown-out patch, as a share of the image
MIN_TEXT_CHARS = 25
LOW_CONFIDENCE = 55.0


def quality_findings(q: forensics.Quality, doc_type: DocumentType) -> list[Finding]:
    out: list[Finding] = []
    if min(q.width, q.height) < MIN_SIDE:
        out.append(Finding(
            id="q_resolution", title="Low image resolution", status="warn", category="quality",
            points=15, detail=f"Image is {q.width}×{q.height}px. Small text may not be readable.",
        ))
    if q.sharpness < MIN_SHARPNESS:
        out.append(Finding(
            id="q_blur", title="Image appears blurry", status="warn", category="quality",
            points=15, detail="The photo is out of focus or shaken, which limits text checks.",
        ))
    if q.brightness < MIN_BRIGHTNESS:
        out.append(Finding(
            id="q_dark", title="Image is too dark", status="warn", category="quality",
            points=10, detail="Low light makes text and fine print harder to read.",
        ))
    # ID cards are not white, so many saturated pixels means glare. Paper
    # documents legitimately have white backgrounds, so skip this for them.
    if doc_type == DocumentType.SA_ID and q.glare_ratio > MAX_GLARE:
        out.append(Finding(
            id="q_glare", title="Glare detected", status="warn", category="quality", points=10,
            detail="Bright reflections may hide parts of the document.",
        ))
    if not out:
        out.append(Finding(
            id="q_ok", title="Image quality is adequate", status="pass", category="quality",
            detail="Resolution, focus and lighting are sufficient for analysis.",
        ))
    return out


def ela_finding(e: forensics.Ela, source_format: str, poor_quality: bool = False,
                processed: str | None = None) -> tuple[Finding, ElaReport]:
    if source_format != "JPEG" or poor_quality or processed:
        if source_format != "JPEG":
            title = "Editing analysis limited for this file type"
            note = ("ELA is most meaningful on JPEG photos. This file is "
                    f"{source_format}, so the result is shown for reference only.")
        elif processed:
            # Scanner apps and WhatsApp change the whole image. That is normal and
            # must not be mistaken for tampering, so ELA carries no weight here.
            title = "Photo was processed by an app"
            note = (f"This photo looks app-processed because {processed}. That is normal, but it "
                    "makes error level analysis unreliable, so it is shown for reference only and "
                    "does not affect the result. The ID number and printed details are still checked.")
        else:
            title = "Editing analysis limited for this image"
            note = "ELA is unreliable on small or blurry images, so the result is shown for reference only."
        return (
            Finding(id="ela", title=title, status="info", category="forensics", detail=note),
            ElaReport(available=True, image=e.image_data_url, anomaly_ratio=e.anomaly_ratio,
                      level="not_applicable", note=note),
        )
    note = ("Error level analysis highlights areas that recompress differently. Bright, "
            "isolated patches can indicate editing. It is supporting evidence only.")
    if e.level == "high":
        f = Finding(id="ela", title="Image shows signs of possible editing", status="warn",
                    category="forensics", points=20,
                    detail="Some regions recompress very differently from the rest of the "
                           "document (error level analysis).")
    elif e.level == "moderate":
        f = Finding(id="ela", title="Minor compression differences found", status="warn",
                    category="forensics", points=8,
                    detail="Some regions recompress slightly differently. This is common in "
                           "forwarded photos but can also indicate editing.")
    else:
        f = Finding(id="ela", title="No strong signs of local editing", status="pass",
                    category="forensics",
                    detail="Compression appears consistent across the image.")
    return f, ElaReport(available=True, image=e.image_data_url,
                        anomaly_ratio=e.anomaly_ratio, level=e.level, note=note)


def _text_findings(text: str, available: bool, confidence: float | None,
                   doc_type: DocumentType, today: date, source: str) -> list[Finding]:
    """OCR/text availability checks plus the document-specific rules."""
    out: list[Finding] = []
    if not available:
        out.append(Finding(
            id="ocr_unavailable", title="Text checks could not run", status="warn",
            category="quality", points=20,
            detail="The OCR engine is not available on this server, so document details "
                   "were not checked. Only image checks were performed.",
        ))
        return out
    if len(text.strip()) < MIN_TEXT_CHARS:
        out.append(Finding(
            id="ocr_no_text", title="Little readable text", status="warn", category="quality",
            points=25,
            detail=("Very little text could be read. Use a sharper, well-lit photo of the "
                    "full document.") if source == "ocr" else "The file contains very little text.",
        ))
        return out
    if confidence is not None and confidence < LOW_CONFIDENCE:
        out.append(Finding(
            id="ocr_confidence", title="Text was hard to read", status="warn",
            category="quality", points=10,
            detail=f"Average OCR confidence was {confidence:.0f}%. Some details "
                   "may have been misread.",
        ))
    if doc_type in business.BUSINESS_TYPES:
        pass  # business rules run after the link scan, which they use
    elif doc_type == DocumentType.SA_ID:
        out += rules.sa_id_rules(text, confidence, today)
    elif doc_type == DocumentType.PAYSLIP:
        out += rules.payslip_rules(text, today)
    elif doc_type == DocumentType.BANK_STATEMENT:
        out += bank_statement.bank_statement_rules(text, today, exact_text=(source == "file"),
                                                   ocr_confidence=confidence)
        out += rules.optional_id_check(text, today)
    else:
        out += rules.proof_of_address_rules(text, today)
    return out


def scan_links(raw: list[links.RawLink]) -> tuple[list[LinkCheck], list[Finding], ThreatIntelReport]:
    """Offline checks for every link, plus live threat intelligence when configured."""
    assessed = [links.assess(r) for r in links.dedupe(raw)]
    web = [a for a in assessed if a.domain and not a.url.lower().startswith(("mailto:", "tel:"))]
    intel = threat_intel.check([a.url for a in web]) if web else {}
    checks: list[LinkCheck] = []
    for a in assessed:
        hits = [IntelResult(provider=h.provider, verdict=h.verdict, detail=h.detail) for h in intel.get(a.url, [])]
        risk, reasons = a.risk, list(a.reasons)
        for h in hits:
            if h.verdict == "malicious":
                risk = "dangerous"
                reasons.insert(0, f"{h.provider}: {h.detail}")
            elif h.verdict == "suspicious" and risk == "low":
                risk = "suspicious"
                reasons.append(f"{h.provider}: {h.detail}")
        checks.append(LinkCheck(url=a.url, domain=a.domain, shown_text=a.shown_text, location=a.location,
                                page=a.page, bbox=list(a.bbox) if a.bbox else None, risk=risk,
                                reasons=reasons, official_of=a.official_of, intel=hits))
    order = {"dangerous": 0, "suspicious": 1, "low": 2}
    checks.sort(key=lambda c: order[c.risk])

    findings: list[Finding] = []
    providers = threat_intel.providers()
    malicious = [c for c in checks if any(i.verdict == "malicious" for i in c.intel)]
    dangerous = [c for c in checks if c.risk == "dangerous"]
    suspicious = [c for c in checks if c.risk == "suspicious"]
    if malicious:
        names = sorted({i.provider for c in malicious for i in c.intel if i.verdict == "malicious"})
        findings.append(Finding(
            id="link_malicious", title="Link flagged by threat intelligence", status="fail", category="security",
            points=60, critical=True,
            detail=f"{len(malicious)} link{'s are' if len(malicious) != 1 else ' is'} on a known phishing or "
                   f"malware list ({', '.join(names)}). Don't open {'them' if len(malicious) != 1 else 'it'}."))
    if dangerous and len(dangerous) > len(malicious):
        first = next(c for c in dangerous if c not in malicious)
        findings.append(Finding(
            id="link_dangerous", title="Dangerous link found", status="fail", category="security", points=60,
            detail=f"{len(dangerous)} link{'s' if len(dangerous) != 1 else ''} use{'s' if len(dangerous) == 1 else ''} "
                   f"phishing tricks, for example {first.domain}: {first.reasons[0]}. Every link is listed below."))
    if suspicious:
        findings.append(Finding(
            id="link_suspicious", title="Suspicious link found", status="warn", category="security",
            points=min(30, 15 * len(suspicious)),
            detail=f"{len(suspicious)} link{'s need' if len(suspicious) != 1 else ' needs'} a closer look "
                   f"({suspicious[0].domain}: {suspicious[0].reasons[0]})."))
    if checks and not dangerous and not suspicious:
        via = f" and checked with {', '.join(providers)}" if providers else ""
        findings.append(Finding(
            id="link_ok", title="No suspicious links", status="pass", category="security",
            detail=f"{len(checks)} link{'s were' if len(checks) != 1 else ' was'} checked for phishing tricks{via}."))
    report = ThreatIntelReport(providers=providers, status=threat_intel.status(),
                               links_checked=len([c for c in checks if c.intel]))
    return checks, findings, report


def _software_finding(software: str | None, kind: str) -> Finding | None:
    edited_with = forensics.editing_software(software)
    if not edited_with:
        return None
    what = "image-editing" if kind == "image" else "editing"
    return Finding(
        id="meta_software", title=f"File saved by {what} software", status="warn",
        category="forensics", points=25,
        detail=f"The file's metadata shows it was last saved with '{edited_with}'.",
    )


def _preview(img: Image.Image) -> str:
    img = img.copy()
    img.thumbnail((1100, 1500))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


NOT_A_PHOTO = ("Error level analysis applies to photos. {what} are checked for hidden text "
               "and edits instead.")


def analyse(data: bytes, doc_type: DocumentType | None = None, today: date | None = None,
            extra_links: list[links.RawLink] | None = None,
            link_source: LinkSource | None = None) -> AnalysisResult:
    """doc_type=None detects the type from the text (raises classify.NeedsDocumentType when unsure).

    extra_links/link_source are set when the document was downloaded from a pasted link: the link
    and its redirects are checked and scored together with the document.
    """
    today = today or date.today()
    measured: forensics.Quality | None = None  # quality findings depend on the type, so they wait
    kind = documents.sniff(data)
    findings: list[Finding] = []
    quality: QualityReport | None = None
    hidden: list[documents.HiddenSpan] = []
    faint: list = []
    page_images: list[Image.Image] = []

    if kind == "image":
        loaded = forensics.load_image(data)
        img = loaded.image
        q = forensics.measure_quality(img)
        quality, measured = QualityReport(**q.__dict__), q
        sw = _software_finding(loaded.software, "image")
        if sw:
            findings.append(sw)
        poor_quality = min(q.width, q.height) < MIN_SIDE or q.sharpness < MIN_SHARPNESS
        gray = forensics.to_gray(img)
        ela_f, ela_report = ela_finding(forensics.error_level_analysis(img), loaded.source_format,
                                        poor_quality, forensics.app_processing(loaded, gray))
        findings.append(ela_f)
        text_out = ocr.extract_text(gray)
        text = text_out.text if text_out.available else ""
        confidence = text_out.confidence
        text_available, source = text_out.available, "ocr"
        ocr_report = OcrReport(available=text_out.available, engine="Tesseract",
                               confidence=confidence, characters=len(text))
        if text_out.available:
            faint = ocr.faint_lines(gray)

    else:
        ext = documents.extract_pdf(data) if kind == "pdf" else documents.extract_docx(data)
        hidden, page_images = ext.hidden, ext.page_images
        what = "PDF files" if kind == "pdf" else "Word documents"
        ela_report = ElaReport(available=False, note=NOT_A_PHOTO.format(what=what))
        sw = _software_finding(ext.software, kind)
        if sw:
            findings.append(sw)
        for a in ext.active:
            findings.append(Finding(id=a.id, title=a.title, detail=a.detail, status="fail" if a.critical
                                    else "warn", category="security", points=a.points, critical=a.critical))

        if kind == "pdf" and not ext.has_text_layer:
            # Scanned PDF: treat each page like a photo.
            q = forensics.measure_quality(page_images[0])
            quality, measured = QualityReport(**q.__dict__), q
            outs = [ocr.extract_text(forensics.to_gray(p)) for p in page_images[:3]]
            text_available = all(o.available for o in outs)
            text = "\n".join(o.text for o in outs if o.available)
            confs = [o.confidence for o in outs if o.confidence is not None]
            confidence = round(sum(confs) / len(confs), 1) if confs else None
            source = "ocr"
            ocr_report = OcrReport(available=text_available, engine="Tesseract (scanned PDF)",
                                   confidence=confidence, characters=len(text))
        else:
            text, confidence, text_available, source = ext.visible_text, None, True, "file"
            engine = "PDF text layer" if kind == "pdf" else "Word document text"
            ocr_report = OcrReport(available=True, engine=engine, characters=len(text))
            findings.append(Finding(
                id="doc_digital", title="Text read directly from the file", status="info",
                category="content",
                detail="This is a digital document, so its text was read exactly rather than "
                       "with OCR.",
            ))

    if doc_type is None:
        found = classify.classify(text if text_available else "")
        if found.type is None:
            raise classify.NeedsDocumentType(found)
        doc_type = found.type
        detection = DetectionReport(auto=True, confidence=found.confidence, suggestions=found.suggestions)
    else:
        detection = DetectionReport(auto=False, confidence="user", suggestions=[])

    if measured is not None:
        findings += quality_findings(measured, doc_type)
    if kind == "docx" and doc_type not in business.BUSINESS_TYPES:
        findings.append(Finding(
            id="doc_editable", title="Editable document format", status="warn",
            category="forensics", points=10,
            detail="Word documents can be changed by anyone. Payslips, IDs and statements are "
                   "normally issued as PDFs or printed copies.",
        ))
    if kind == "pdf" and ext.modified_after_creation and doc_type not in (DocumentType.CONTRACT,
                                                                          DocumentType.OTHER):
        findings.append(Finding(
            id="pdf_modified", title="PDF was changed after it was created", status="warn",
            category="forensics", points=10,
            detail="The file contains later edits on top of the original. This is normal for "
                   "signed or filled-in forms, but unusual for an invoice, payslip or statement.",
        ))

    findings += _text_findings(text, text_available, confidence, doc_type, today, source)

    screening = manipulation.check(text if text_available else "", hidden, faint)
    findings += screening.findings

    raw_links = list(extra_links or []) + (list(ext.links) if kind != "image" else [])
    if text_available:
        raw_links += links.find_in_text(text)
    for h in screening.hidden:
        for r in links.find_in_text(h.text, location=h.location, hidden=True):
            r.page, r.bbox = h.page, tuple(h.bbox) if h.bbox else None
            raw_links.append(r)
    link_checks, link_findings, intel_report = scan_links(raw_links)
    findings += link_findings
    if doc_type in business.BUSINESS_TYPES and text_available and len(text.strip()) >= MIN_TEXT_CHARS:
        findings += business.business_rules(text, doc_type, today, [c.domain for c in link_checks],
                                            exact_text=(source == "file"))

    verdict, risk = scoring.score(findings)
    order = {"fail": 0, "warn": 1, "pass": 2, "info": 3}
    findings.sort(key=lambda f: (order[f.status], -f.points))

    # Page previews for PDFs: page 1 plus pages with hidden text (max 3).
    pages: list[PagePreview] = []
    if page_images:
        wanted = [1] + sorted({h.page for h in screening.hidden if h.page}
                              | {c.page for c in link_checks if c.page and c.risk != "low"})
        for pno in list(dict.fromkeys(wanted))[:3]:
            if 1 <= pno <= len(page_images):
                pages.append(PagePreview(page=pno, image=_preview(page_images[pno - 1])))

    recommendation = scoring.recommendation(doc_type, verdict, findings)
    ai_context = explainer.build_context(doc_type.label, verdict, risk, findings, recommendation)

    return AnalysisResult(
        scan_id=uuid.uuid4().hex[:12],
        document_type=doc_type,
        document_label=doc_type.label,
        detection=detection,
        verdict=verdict,
        risk_score=risk,
        headline=scoring.HEADLINES[verdict],
        summary=scoring.summary(verdict, findings),
        findings=findings,
        recommendation=recommendation,
        file_type=kind,
        quality=quality,
        ela=ela_report,
        ocr=ocr_report,
        hidden_text=screening.hidden,
        pages=pages,
        prompt_guard=screening.report,
        injection=screening.injection,
        links=link_checks,
        threat_intel=intel_report,
        identity_check=(identity_check.offer(text) if doc_type == DocumentType.SA_ID and text_available
                        else None),
        processed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        disclaimer=scoring.DISCLAIMER,
        ai_context=ai_context,
        ai_token=explainer.sign(ai_context),
        source=link_source,
    )
