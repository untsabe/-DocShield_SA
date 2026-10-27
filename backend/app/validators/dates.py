"""Date extraction from OCR text. Handles the formats common on SA documents."""
from __future__ import annotations

import re
from datetime import date

MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "SEPT": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
_MONTH_RE = r"(JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?|SEPT?(?:EMBER)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)"

PATTERNS = [
    # 1991-07-26, 1991/07/26, 1991.07.26
    (re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)"), "ymd"),
    # 26-07-1991, 26/07/1991 (SA convention is day first)
    (re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)"), "dmy"),
    # 26 JUL 1991, 26 July 1991
    (re.compile(rf"(?<!\d)(\d{{1,2}})\s*{_MONTH_RE}\.?,?\s*(\d{{4}})(?!\d)", re.I), "d_mon_y"),
    # July 26, 1991
    (re.compile(rf"{_MONTH_RE}\.?\s+(\d{{1,2}}),?\s+(\d{{4}})(?!\d)", re.I), "mon_d_y"),
]


def _month(token: str) -> int:
    t = token.upper()
    return MONTHS.get(t[:4]) or MONTHS[t[:3]]


def find_dates(text: str) -> list[tuple[date, int]]:
    """Return (date, position) pairs for every parseable date in the text."""
    found: list[tuple[date, int]] = []
    for pattern, kind in PATTERNS:
        for m in pattern.finditer(text):
            try:
                if kind == "ymd":
                    d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                elif kind == "dmy":
                    d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                elif kind == "d_mon_y":
                    d = date(int(m.group(3)), _month(m.group(2)), int(m.group(1)))
                else:
                    d = date(int(m.group(3)), _month(m.group(1)), int(m.group(2)))
            except (ValueError, KeyError):
                continue
            if 1900 <= d.year <= 2100:
                found.append((d, m.start()))
    found.sort(key=lambda x: x[1])
    return found


def find_date_near(text: str, labels: list[str], window: int = 60) -> date | None:
    """Find the first date appearing shortly after any of the given labels."""
    upper = text.upper()
    dates = find_dates(text)
    for label in labels:
        for lm in re.finditer(label, upper):
            for d, pos in dates:
                if lm.end() <= pos <= lm.end() + window:
                    return d
    return None


def months_between(earlier: date, later: date) -> float:
    return (later - earlier).days / 30.44
