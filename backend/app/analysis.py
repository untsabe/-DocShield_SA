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

from . import documents, explainer, forensics, manipulation, ocr, rules, scoring
from .models import (
    AnalysisResult, DocumentType, ElaReport, Finding, OcrReport, PagePreview, QualityReport,
)

MIN_SIDE = 500
MIN_SHARPNESS = 40.0
MIN_BRIGHTNESS = 55.0
MAX_GLARE = 0.08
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


def ela_finding(e: forensics.Ela, source_format: str, poor_quality: bool = False) -> tuple[Finding, ElaReport]:
    if source_format != "JPEG" or poor_quality:
        note = (
            "ELA is unreliable on small or blurry images, so the result is shown for reference only."
            if poor_quality and source_format == "JPEG" else
            "ELA is most meaningful on JPEG photos. This file is "
            f"{source_format}, so the result is shown for reference only."
        )
        return (
            Finding(id="ela", title="Editing analysis limited for this file type",
                    status="info", category="forensics", detail=note),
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
    if doc_type == DocumentType.SA_ID:
        out += rules.sa_id_rules(text, confidence, today)
    elif doc_type == DocumentType.PAYSLIP:
        out += rules.payslip_rules(text, today)
    else:
        out += rules.proof_of_address_rules(text, today)
    return out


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


def analyse(data: bytes, doc_type: DocumentType, today: date | None = None) -> AnalysisResult:
    today = today or date.today()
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
        quality = QualityReport(**q.__dict__)
        findings += quality_findings(q, doc_type)
        sw = _software_finding(loaded.software, "image")
        if sw:
            findings.append(sw)
        poor_quality = min(q.width, q.height) < MIN_SIDE or q.sharpness < MIN_SHARPNESS
        ela_f, ela_report = ela_finding(forensics.error_level_analysis(img), loaded.source_format,
                                        poor_quality)
        findings.append(ela_f)
        gray = forensics.to_gray(img)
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
        if kind == "docx":
            findings.append(Finding(
                id="doc_editable", title="Editable document format", status="warn",
                category="forensics", points=10,
                detail="Word documents can be changed by anyone. Payslips, IDs and statements are "
                       "normally issued as PDFs or printed copies.",
            ))
        if ext.modified_after_creation:
            findings.append(Finding(
                id="pdf_modified", title="PDF was changed after it was created", status="warn",
                category="forensics", points=10,
                detail="The file contains later edits on top of the original. This is normal for "
                       "signed or filled-in forms, but unusual for a payslip or statement.",
            ))

        if kind == "pdf" and not ext.has_text_layer:
            # Scanned PDF: treat each page like a photo.
            q = forensics.measure_quality(page_images[0])
            quality = QualityReport(**q.__dict__)
            findings += quality_findings(q, doc_type)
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

    findings += _text_findings(text, text_available, confidence, doc_type, today, source)

    screening = manipulation.check(text if text_available else "", hidden, faint)
    findings += screening.findings

    verdict, risk = scoring.score(findings)
    order = {"fail": 0, "warn": 1, "pass": 2, "info": 3}
    findings.sort(key=lambda f: (order[f.status], -f.points))

    # Page previews for PDFs: page 1 plus pages with hidden text (max 3).
    pages: list[PagePreview] = []
    if page_images:
        wanted = [1] + sorted({h.page for h in screening.hidden if h.page})
        for pno in list(dict.fromkeys(wanted))[:3]:
            if 1 <= pno <= len(page_images):
                pages.append(PagePreview(page=pno, image=_preview(page_images[pno - 1])))

    recommendation = scoring.recommendation(doc_type, verdict, findings)
    ai_context = explainer.build_context(doc_type.label, verdict, risk, findings, recommendation)

    return AnalysisResult(
        scan_id=uuid.uuid4().hex[:12],
        document_type=doc_type,
        document_label=doc_type.label,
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
        processed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        disclaimer=scoring.DISCLAIMER,
        ai_context=ai_context,
        ai_token=explainer.sign(ai_context),
    )
