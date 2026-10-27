"""Small text helpers shared by the document rule sets."""
from __future__ import annotations

import re

AMOUNT_RE = re.compile(
    r"(?<![\d.,])R?\s?(\d{1,3}(?:[ ,]\d{3})+|\d+)[.,](\d{2})(?![\d])"
)


def normalise(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text.upper())


def parse_amounts(line: str) -> list[float]:
    out = []
    for m in AMOUNT_RE.finditer(line):
        whole = re.sub(r"[ ,]", "", m.group(1))
        out.append(float(f"{whole}.{m.group(2)}"))
    return out


def amount_after_label(text: str, labels: list[str]) -> float | None:
    """Find the amount on the same line as a label (or the next line)."""
    lines = normalise(text).splitlines()
    for label in labels:
        rx = re.compile(rf"\b{label}\b")
        for i, line in enumerate(lines):
            m = rx.search(line)
            if not m:
                continue
            amounts = parse_amounts(line[m.end():])
            if not amounts and i + 1 < len(lines):
                amounts = parse_amounts(lines[i + 1])
            if amounts:
                return amounts[-1]
    return None


def contains_any(text: str, keywords: list[str]) -> list[str]:
    t = normalise(text)
    return [k for k in keywords if re.search(rf"\b{k}\b", t)]


def rand(value: float) -> str:
    return "R " + f"{value:,.2f}".replace(",", " ")
