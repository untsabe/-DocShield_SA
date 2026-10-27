"""Analysis pipeline: image checks + OCR + document rules -> scored result.

Everything happens in memory. Nothing is written to disk or logged.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from . import forensics, ocr, rules, scoring
from .models import (
    AnalysisResult, DocumentType, ElaReport, Finding, OcrReport, QualityReport,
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


def ela_finding(e: forensics.Ela, source_format: str) -> tuple[Finding, ElaReport]:
    if source_format != "JPEG":
        note = ("ELA is most meaningful on JPEG photos. This file is "
                f"{source_format}, so the result is shown for reference only.")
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


def analyse(data: bytes, doc_type: DocumentType, today: date | None = None) -> AnalysisResult:
    today = today or date.today()
    loaded = forensics.load_image(data)
    img = loaded.image
    findings: list[Finding] = []

    q = forensics.measure_quality(img)
    findings += quality_findings(q, doc_type)

    edited_with = forensics.editing_software(loaded.software)
    if edited_with:
        findings.append(Finding(
            id="meta_software", title="File saved by image-editing software", status="warn",
            category="forensics", points=25,
            detail=f"The file's metadata shows it was last saved with '{edited_with}'.",
        ))

    ela_f, ela_report = ela_finding(forensics.error_level_analysis(img), loaded.source_format)
    findings.append(ela_f)

    text_out = ocr.extract_text(forensics.to_gray(img))
    text = text_out.text if text_out.available else ""
    if not text_out.available:
        findings.append(Finding(
            id="ocr_unavailable", title="Text checks could not run", status="warn",
            category="quality", points=20,
            detail="The OCR engine is not available on this server, so document details "
                   "were not checked. Only image checks were performed.",
        ))
    elif len(text.strip()) < MIN_TEXT_CHARS:
        findings.append(Finding(
            id="ocr_no_text", title="Little readable text", status="warn", category="quality",
            points=25,
            detail="Very little text could be read. Use a sharper, well-lit photo of the "
                   "full document.",
        ))
    else:
        if text_out.confidence is not None and text_out.confidence < LOW_CONFIDENCE:
            findings.append(Finding(
                id="ocr_confidence", title="Text was hard to read", status="warn",
                category="quality", points=10,
                detail=f"Average OCR confidence was {text_out.confidence:.0f}%. Some details "
                       "may have been misread.",
            ))
        if doc_type == DocumentType.SA_ID:
            findings += rules.sa_id_rules(text, text_out.confidence, today)
        elif doc_type == DocumentType.PAYSLIP:
            findings += rules.payslip_rules(text, today)
        else:
            findings += rules.proof_of_address_rules(text, today)

    verdict, risk = scoring.score(findings)
    order = {"fail": 0, "warn": 1, "pass": 2, "info": 3}
    findings.sort(key=lambda f: (order[f.status], -f.points))

    return AnalysisResult(
        scan_id=uuid.uuid4().hex[:12],
        document_type=doc_type,
        document_label=doc_type.label,
        verdict=verdict,
        risk_score=risk,
        headline=scoring.HEADLINES[verdict],
        summary=scoring.summary(verdict, findings),
        findings=findings,
        recommendation=scoring.recommendation(doc_type, verdict, findings),
        quality=QualityReport(**q.__dict__),
        ela=ela_report,
        ocr=OcrReport(available=text_out.available, engine="Tesseract",
                      confidence=text_out.confidence, characters=len(text)),
        processed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        disclaimer=scoring.DISCLAIMER,
    )
