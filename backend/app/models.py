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
Category = Literal["validation", "consistency", "forensics", "quality", "content"]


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


Verdict = Literal["GREEN", "AMBER", "RED"]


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
    quality: QualityReport
    ela: ElaReport
    ocr: OcrReport
    processed_at: str
    disclaimer: str
