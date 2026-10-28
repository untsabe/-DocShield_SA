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
from .models import Finding, HiddenText, InjectionItem, InjectionReport, PromptGuardReport

PG_FLAG = 0.8  # Prompt Guard probability treated as "likely injection"
# A document that discusses prompt injection (training material, an article) quotes the
# same words an attack uses. Visible, double-quoted examples in such a document are
# reported as a quotation, not an attack. Hidden text never qualifies.
DISCUSSION = re.compile(r"\b(prompt[-\s]injections?|injection\s+attacks?|"
                        r"attackers?\s+(may|might|can|could|often|use|write|hide))\b", re.I)
QUOTED = re.compile(r"[\"“”]([^\"“”]{6,300})[\"“”]")
SEGMENT_LINES = 6
MAX_SEGMENTS = 60


@dataclass
class ManipulationResult:
    findings: list[Finding]
    hidden: list[HiddenText]
    report: PromptGuardReport
    injection: InjectionReport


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


def _visible_injections(visible_text: str) -> list[InjectionItem]:
    """Visible lines (or two joined lines, when a sentence wraps) that match the injection rules."""
    lines = [l.strip() for l in visible_text.splitlines() if l.strip()]
    items: list[InjectionItem] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        labels = injection.strong_labels(line)
        if labels:
            items.append(InjectionItem(text=line[:500], source="visible", location="Visible text",
                                       techniques=labels))
            used.add(i)
    for i in range(len(lines) - 1):
        if i in used or i + 1 in used:
            continue
        joined = f"{lines[i]} {lines[i + 1]}"
        labels = injection.strong_labels(joined)
        if labels:
            items.append(InjectionItem(text=joined[:500], source="visible", location="Visible text",
                                       techniques=labels))
            used.update({i, i + 1})
    return items


def _only_quoted_discussion(visible_text: str, items: list[InjectionItem]) -> bool:
    """True when every visible instruction sits inside double quotes in a document about the topic."""
    if not items or not DISCUSSION.search(visible_text):
        return False
    for item in items:
        quoted = " ".join(m.group(1) for m in QUOTED.finditer(item.text))
        if not quoted or not injection.strong_labels(quoted):
            return False
        if injection.strong_labels(QUOTED.sub(" ", item.text)):
            return False  # an instruction outside the quotes
    return True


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

    visible_items = _visible_injections(visible_text)
    quoted_only = not any(_hostile(h) for h in out) and _only_quoted_discussion(visible_text, visible_items)
    if quoted_only:
        rule_finding = Finding(
            id="sec_injection_quoted", title="Quotes AI-instruction wording", status="warn",
            category="security", points=10,
            detail="The document quotes instructions aimed at AI tools in what reads like a discussion "
                   "or example, such as an article about prompt injection. It is not treated as an attack, "
                   "but an AI agent could still follow the quoted words, so review it before passing it "
                   "to one.")
    else:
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

    # Everything that tries to instruct AI tools, with the exact text, for the results page.
    items = [InjectionItem(text=h.text[:500], source="hidden", location=h.location, page=h.page,
                           reasons=h.reasons, techniques=injection.strong_labels(h.text),
                           prompt_guard=h.injection_score) for h in out if _hostile(h)]
    items += [] if quoted_only else visible_items
    covered = " ".join(i.text for i in items)
    for seg, s in zip(segments, segment_scores):
        if s is not None and s >= PG_FLAG and seg.strip()[:60] not in covered:
            items.append(InjectionItem(text=seg.strip()[:500], source="visible", location="Visible text",
                                       prompt_guard=s))
    # OCR reads photos in several passes, so the same sentence can appear more than once.
    seen: set[str] = set()
    unique = []
    for i in items:
        key = re.sub(r"\W+", "", i.text.lower())
        if key not in seen:
            seen.add(key)
            unique.append(i)
    items = unique
    techniques = sorted({t for i in items for t in i.techniques})
    detected = bool(items) or any(f.id in ("sec_injection", "sec_promptguard") for f in findings)
    if quoted_only and not any(f.id == "sec_promptguard" for f in findings):
        detected = False  # a quotation in a discussion, not an attack
    return ManipulationResult(findings, out, report,
                              InjectionReport(detected=detected, techniques=techniques, items=items))
