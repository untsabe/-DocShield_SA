"""Manipulation screening: hidden text, injection rules and Prompt Guard.

Combines three signals:
1. Hidden text found in the file (PDF/Word formatting, faint text in photos).
2. The regex injection rules (injection.py).
3. Prompt Guard 2's injection probability for every hidden item and for the
   visible text, split into segments.

Hidden text itself is returned to the user (it's their document) so it can be
highlighted, but it is never put in findings text or sent to any AI.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import injection, promptguard
from .documents import HiddenSpan
from .models import Finding, HiddenText, PromptGuardReport

PG_FLAG = 0.8  # Prompt Guard probability treated as "likely injection"
SEGMENT_LINES = 6
MAX_SEGMENTS = 60


@dataclass
class ManipulationResult:
    findings: list[Finding]
    hidden: list[HiddenText]
    report: PromptGuardReport


def _segments(text: str) -> list[str]:
    lines = [l for l in text.splitlines() if l.strip()]
    segs = ["\n".join(lines[i:i + SEGMENT_LINES]) for i in range(0, len(lines), SEGMENT_LINES)]
    return segs[:MAX_SEGMENTS]


def _hostile(h: HiddenText) -> bool:
    return h.matches_injection_rules or (h.injection_score or 0) >= PG_FLAG


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]{3,}", text.lower())]


def _seen_normally(line: str, visible_words: set[str]) -> bool:
    """True if normal OCR already read most of this line, i.e. it isn't faint."""
    words = _words(line)
    return bool(words) and sum(w in visible_words for w in words) / len(words) >= 0.6


def check(visible_text: str, hidden: list[HiddenSpan],
          faint: list[tuple[str, tuple[float, float, float, float]]] | None = None) -> ManipulationResult:
    # The contrast-boosted pass also re-reads normal text; keep only lines the
    # normal OCR pass could not see.
    visible_words = set(_words(visible_text))
    faint_items = [HiddenSpan(location="Image", text=t, bbox=b,
                              reasons=["very faint text that is hard to see"])
                   for t, b in faint or [] if not _seen_normally(t, visible_words)]
    candidates = hidden + faint_items
    segments = _segments(visible_text)
    scores = promptguard.score([c.text for c in candidates] + segments)
    item_scores = scores[:len(candidates)] if scores is not None else [None] * len(candidates)
    segment_scores = scores[len(candidates):] if scores is not None else []

    out: list[HiddenText] = []
    for c, s in zip(candidates, item_scores):
        item = HiddenText(location=c.location, page=c.page, bbox=list(c.bbox) if c.bbox else None,
                          text=c.text, reasons=c.reasons, before=c.before, after=c.after,
                          injection_score=s, matches_injection_rules=injection.looks_like_injection(c.text))
        # Faint text in photos (light watermarks, footers) is normal unless it reads like an instruction.
        if c.location == "Image" and not _hostile(item):
            continue
        out.append(item)

    findings: list[Finding] = []
    if out:
        hostile = [h for h in out if _hostile(h)]
        reasons = sorted({r for h in out for r in h.reasons})
        n = len(out)
        where = f"{n} piece{'s' if n != 1 else ''} of text {'are' if n != 1 else 'is'} hidden from view"
        if hostile:
            findings.append(Finding(
                id="sec_hidden", title="Hidden instructions found", status="fail", category="security",
                points=40,
                detail=f"{where} ({'; '.join(reasons)}), and {len(hostile)} contain{'s' if len(hostile) == 1 else ''} "
                       "instructions aimed at AI screening tools. The exact text is highlighted below.",
            ))
        else:
            findings.append(Finding(
                id="sec_hidden", title="Hidden text found", status="warn", category="security", points=20,
                detail=f"{where} ({'; '.join(reasons)}). Genuine documents rarely hide text. "
                       "The exact text is highlighted below.",
            ))

    all_text = visible_text + "\n" + "\n".join(h.text for h in out)
    rule_finding = injection.injection_finding(all_text)
    if rule_finding:
        findings.append(rule_finding)

    all_scores = [s for s in (list(item_scores) + list(segment_scores)) if s is not None]
    max_score = max(all_scores) if all_scores else None
    if scores is not None and max_score is not None and max_score >= PG_FLAG:
        flagged = sum(1 for s in all_scores if s >= PG_FLAG)
        findings.append(Finding(
            id="sec_promptguard", title="AI injection classifier flagged text", status="warn",
            category="security", points=15 if rule_finding else 30,
            detail=f"Prompt Guard 2 rated {flagged} text segment{'s' if flagged != 1 else ''} as a likely "
                   f"prompt-injection attempt (highest {max_score:.0%}).",
        ))

    report = PromptGuardReport(
        available=scores is not None, model=promptguard.model_id(), status=promptguard.status(),
        segments_scored=len(all_scores), max_score=max_score,
    )
    return ManipulationResult(findings, out, report)
