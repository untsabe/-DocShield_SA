"""Shared result types."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    SA_ID = "sa_id"
    PAYSLIP = "payslip"
    PROOF_OF_ADDRESS = "proof_of_address"

    @property
    def label(self) -> str:
        return {
            "sa_id": "South African identity document",
            "payslip": "Payslip",
            "proof_of_address": "Proof of address",
        }[self.value]


Status = Literal["pass", "warn", "fail", "info"]
Category = Literal["validation", "consistency", "forensics", "quality", "content", "security"]


class Finding(BaseModel):
    id: str
    title: str
    detail: str
    status: Status
    category: Category
    points: int = 0  # risk points this finding adds to the score
    critical: bool = False  # a critical failure forces a RED verdict


class Recommendation(BaseModel):
    title: str
    text: str
    steps: list[str] = Field(default_factory=list)


class QualityReport(BaseModel):
    width: int
    height: int
    sharpness: float
    brightness: float
    glare_ratio: float


class ElaReport(BaseModel):
    available: bool
    image: str | None = None  # PNG data URL, generated in memory
    anomaly_ratio: float | None = None
    level: Literal["low", "moderate", "high", "not_applicable"] = "not_applicable"
    note: str


class OcrReport(BaseModel):
    available: bool
    engine: str
    confidence: float | None = None
    characters: int = 0


class HiddenText(BaseModel):
    """Text in the file that a person viewing or printing it would not see."""
    location: str  # e.g. "Page 1", "Comment", "Header", "Image"
    page: int | None = None  # 1-based page number (PDF)
    bbox: list[float] | None = None  # x0, y0, x1, y1 as fractions of the page/image
    text: str
    reasons: list[str]
    before: str = ""  # visible text just before (Word documents)
    after: str = ""
    injection_score: float | None = None  # Prompt Guard probability, 0-1
    matches_injection_rules: bool = False


class PagePreview(BaseModel):
    page: int
    image: str  # JPEG data URL rendered in memory


class PromptGuardReport(BaseModel):
    available: bool
    model: str
    status: str
    segments_scored: int = 0
    max_score: float | None = None


Verdict = Literal["GREEN", "AMBER", "RED"]
FileType = Literal["image", "pdf", "docx"]


class AiFinding(BaseModel):
    id: str
    title: str
    detail: str
    status: Status
    category: Category


class AiContext(BaseModel):
    """The only data the optional AI explainer ever sees.

    Built from DocShield's own findings (never raw document text), with every
    digit redacted, and signed so a client cannot alter it before sending it back.
    """
    document_type: str
    verdict: Verdict
    risk_score: int
    findings: list[AiFinding]
    recommendation_title: str
    recommendation_steps: list[str]


class ExplainRequest(BaseModel):
    context: AiContext
    token: str = Field(min_length=64, max_length=64)
    question: str | None = Field(default=None, max_length=300)


class ExplainResponse(BaseModel):
    summary: str
    key_points: list[str]
    next_steps: list[str]
    answer: str
    source: Literal["claude", "built-in"]
    model: str
    disclaimer: str


class AnalysisResult(BaseModel):
    scan_id: str
    document_type: DocumentType
    document_label: str
    verdict: Verdict
    risk_score: int
    headline: str
    summary: str
    findings: list[Finding]
    recommendation: Recommendation
    file_type: FileType
    quality: QualityReport | None  # None for digital PDFs and Word files
    ela: ElaReport
    ocr: OcrReport
    hidden_text: list[HiddenText]
    pages: list[PagePreview]
    prompt_guard: PromptGuardReport
    processed_at: str
    disclaimer: str
    ai_context: AiContext
    ai_token: str
