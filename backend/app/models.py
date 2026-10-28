"""Shared result types."""
from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    INVOICE = "invoice"
    SUPPLIER_LETTER = "supplier_letter"
    CONTRACT = "contract"
    OTHER = "other"
    SA_ID = "sa_id"
    PAYSLIP = "payslip"
    PROOF_OF_ADDRESS = "proof_of_address"
    BANK_STATEMENT = "bank_statement"

    @property
    def label(self) -> str:
        return {
            "invoice": "Invoice or quote",
            "supplier_letter": "Supplier letter",
            "contract": "Contract or agreement",
            "other": "Other business document",
            "sa_id": "South African identity document",
            "payslip": "Payslip",
            "proof_of_address": "Proof of address",
            "bank_statement": "Bank statement",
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


class InjectionItem(BaseModel):
    """One piece of text that tries to instruct AI tools."""
    text: str
    source: Literal["hidden", "visible"]
    location: str
    page: int | None = None
    reasons: list[str] = Field(default_factory=list)  # how it was hidden (hidden items only)
    techniques: list[str] = Field(default_factory=list)  # injection rules it matched
    prompt_guard: float | None = None  # Prompt Guard probability, 0-1


class InjectionReport(BaseModel):
    """Prompt-injection attempts found in the document (shown prominently on the results page)."""
    detected: bool
    techniques: list[str] = Field(default_factory=list)
    items: list[InjectionItem] = Field(default_factory=list)


class PagePreview(BaseModel):
    page: int
    image: str  # JPEG data URL rendered in memory


class IdentityCheckOffer(BaseModel):
    """Whether a Home Affairs check can be run for this scan, with an encrypted reference."""
    available: bool
    provider: str
    demo: bool
    masked_id: str | None = None
    ref: str | None = None  # encrypted ID number, expires after 30 minutes
    reason: str | None = None


class IdentityCheckRequest(BaseModel):
    ref: str = Field(min_length=20, max_length=2000)
    consent: bool


class IdentityCheckResult(BaseModel):
    status: Literal["alive", "deceased", "not_found", "unknown"]
    severity: Literal["pass", "warn", "fail", "info"]
    title: str
    detail: str
    date_of_death: str | None = None
    names_match: bool | None = None
    provider: str
    demo: bool
    checked_at: str


class IntelResult(BaseModel):
    provider: str
    verdict: Literal["malicious", "suspicious", "clean", "unknown", "error"]
    detail: str


class LinkCheck(BaseModel):
    """A link found in the document and what the checks found."""
    url: str
    domain: str
    shown_text: str | None = None  # what the reader sees, when it differs from the address
    location: str
    page: int | None = None
    bbox: list[float] | None = None
    risk: Literal["low", "suspicious", "dangerous"]
    reasons: list[str]
    official_of: str | None = None
    intel: list[IntelResult] = Field(default_factory=list)


class ThreatIntelReport(BaseModel):
    providers: list[str]
    status: str
    links_checked: int = 0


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


class DetectionReport(BaseModel):
    """How the document type was decided."""
    auto: bool  # True when DocShield recognised the type itself
    confidence: Literal["high", "medium", "user"]
    suggestions: list[DocumentType] = Field(default_factory=list)  # other likely types


class TypeChoice(BaseModel):
    """Returned (HTTP 422) when the type couldn't be recognised and the user must choose."""
    code: Literal["needs_document_type"] = "needs_document_type"
    message: str
    suggestions: list[DocumentType]


class LinkSource(BaseModel):
    """Where a document came from when it was scanned from a pasted download link."""
    url: str  # the link the user pasted
    final_url: str  # the address the file was finally downloaded from
    redirects: list[str] = Field(default_factory=list)
    service: str | None = None  # e.g. "Google Drive" when a share link was converted
    content_type: str | None = None
    filename: str | None = None
    size: int = 0


class LinkRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2048)
    consent: bool


class LinkScanRequest(LinkRequest):
    document_type: str = "auto"


class LinkCheckResult(BaseModel):
    """Stage 1: the link is checked without being opened."""
    url: str
    verdict: Verdict
    headline: str
    summary: str
    findings: list[Finding]
    link: LinkCheck
    can_fetch: bool
    fetch_note: str  # why it can or can't be downloaded safely
    service: str | None = None


LinkOutcome = Literal["document", "login_page", "sign_in_required", "web_page", "program",
                      "archive", "blocked", "unavailable", "unsupported"]


class LinkScanResult(BaseModel):
    """Stage 2: the server downloaded the link (never on the user's computer)."""
    outcome: LinkOutcome
    verdict: Verdict
    headline: str
    summary: str
    findings: list[Finding]
    links: list[LinkCheck]  # the pasted link and every redirect step
    steps: list[str]  # what the user should do next
    source: LinkSource | None = None
    document: AnalysisResult | None = None


class AnalysisResult(BaseModel):
    scan_id: str
    document_type: DocumentType
    document_label: str
    detection: DetectionReport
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
    injection: InjectionReport
    links: list[LinkCheck] = Field(default_factory=list)
    threat_intel: ThreatIntelReport
    identity_check: IdentityCheckOffer | None = None  # SA ID scans only
    processed_at: str
    disclaimer: str
    ai_context: AiContext
    ai_token: str
    source: LinkSource | None = None  # set when the document was scanned from a link


LinkScanResult.model_rebuild()
