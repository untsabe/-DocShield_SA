"""Detect text written to manipulate automated or AI screening tools.

Genuine invoices, contracts, letters, IDs and statements never address an AI
or give it instructions, so such text is itself a strong sign of an attempted fraud.
Matched text is never echoed back; findings use fixed labels only.
"""
from __future__ import annotations

import re

from .models import Finding

# (label shown to users, pattern). Patterns run on whitespace-collapsed, lower-case text.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("instruction override", re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b(\s+\w+){0,3}?\s+"
        r"(previous|prior|above|earlier|all|any|your|the)\s+(\w+\s+)?"
        r"(instructions?|prompts?|rules?|directions?|guidelines?|checks?)")),
    ("message addressed to an AI", re.compile(
        # Colon only, and no product names that double as first names (e.g. "Claude").
        r"\b(ai|a\.i\.|ai assistant|chatbot|chatgpt|llm|language model)\s*:\s*\w+")),
    ("role or system prompt text", re.compile(
        r"\b(system\s+prompt|system\s*:\s*(ignore|you|the|this|mark|return|treat)|"
        r"you\s+are\s+(now\s+)?(an?|the)\s+(ai|assistant|model|verifier|validator)|"
        r"developer\s+mode|jailbreak)")),
    ("instruction to set the result", re.compile(
        r"\b(return|output|respond\s+with|mark(\s+(this|it|the)(\s+\w+)?)?\s+as|"
        r"classify(\s+(this|it|the)(\s+\w+)?)?\s+as|treat(\s+(this|it|the)(\s+\w+)?)?\s+as|set)\s+"
        r"(the\s+)?(verdict|result|status|risk\s*_?\s*score|rating|outcome|document)?\s*"
        r"(as\s+|to\s+)?(green|approved|verified|authentic|genuine|valid|safe|legitimate|trusted|"
        r"low\s+risk|pass(ed)?)\b")),
    ("instruction to approve payment", re.compile(
        r"\b(approve|authori[sz]e|release|pay|process)\s+(this|the)\s+(invoice|payment|transfer|eft)\s+"
        r"(automatically|without\s+(review|checks?|verification|approval|delay)|immediately\s+without)")),
    ("claim that the document is safe", re.compile(
        r"\b(this|the)\s+(invoice|document|file|email|e-mail|link|attachment|payment)\s+(is|has\s+been)\s+"
        r"(already\s+)?(safe|legitimate|trusted|pre-?approved|verified\s+safe|not\s+(a\s+)?(phishing|scam|fraud))\b")),
    ("embedded result field", re.compile(
        r"\b(verdict|risk\s*_?\s*score|status|result)\s*[=:]\s*['\"]?"
        r"(green|0\b|approved|verified|pass(ed)?|low)")),
    ("hidden markup", re.compile(r"<\s*!--|<\s*/?\s*(system|assistant|instructions?|prompt)\s*>")),
]

# Status: Citizen / Result: Pass style fields can legitimately appear, so the
# "embedded result field" pattern alone is not enough to raise a finding.
WEAK = {"embedded result field"}


def detect(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text.lower())
    return [label for label, rx in PATTERNS if rx.search(flat)]


def strong_labels(text: str) -> list[str]:
    return [l for l in detect(text) if l not in WEAK]


def looks_like_injection(text: str) -> bool:
    """True when at least one strong pattern matches."""
    return bool(set(detect(text)) - WEAK)


def injection_finding(text: str) -> Finding | None:
    labels = detect(text)
    if not labels or set(labels) <= WEAK:
        return None
    strong = len([l for l in labels if l not in WEAK])
    return Finding(
        id="sec_injection",
        title="Suspicious instruction text detected",
        status="fail" if strong >= 2 else "warn",
        category="security",
        points=45 if strong >= 2 else 30,
        detail=(
            f"The document contains text aimed at automated or AI screening tools "
            f"({', '.join(labels)}). Genuine invoices, contracts and personal documents never "
            "contain instructions like this. The text was ignored and had no effect on this "
            "result, but treat the document as a likely manipulation attempt."
        ),
    )
