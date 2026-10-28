"""Bank statement rules.

The core check is arithmetic: on a genuine statement every transaction moves
the running balance by exactly its amount, and the opening balance plus all
transactions equals the closing balance. Editing a salary deposit or a
balance without redoing every later line breaks this, and it is the most
common way bank statements are faked for rental and credit applications.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from .models import Finding
from .validators.dates import MONTHS, find_date_near, months_between
from .validators.text import contains_any, normalise, rand

# Universal branch codes of the main South African banks.
UNIVERSAL_BRANCH_CODES = {
    "ABSA": "632005",
    "CAPITEC": "470010",
    "FNB": "250655",
    "NEDBANK": "198765",
    "STANDARD BANK": "051001",
    "INVESTEC": "580105",
    "TYMEBANK": "678910",
    "DISCOVERY BANK": "679000",
    "AFRICAN BANK": "430000",
}
BANK_ALIASES = {
    "FIRST NATIONAL BANK": "FNB", "FIRSTRAND": "FNB", "TYME BANK": "TYMEBANK",
    "STANDARD BANK OF SOUTH AFRICA": "STANDARD BANK", "ABSA BANK": "ABSA",
}
STATEMENT_TERMS = ["STATEMENT", "OPENING BALANCE", "CLOSING BALANCE", "ACCOUNT NUMBER", "BALANCE",
                   "BRANCH CODE", "TRANSACTION", "STATEMENT PERIOD", "AVAILABLE BALANCE"]
TOLERANCE = 0.02  # rand

_MON = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEPT?|OCT|NOV|DEC)[A-Z]*"
DATE_AT_START = re.compile(
    rf"^\s*(?:(?P<y1>\d{{4}})[-/.](?P<m1>\d{{1,2}})[-/.](?P<d1>\d{{1,2}})"
    rf"|(?P<d2>\d{{1,2}})[-/.](?P<m2>\d{{1,2}})(?:[-/.](?P<y2>\d{{2,4}}))?"
    rf"|(?P<d3>\d{{1,2}})\s+(?P<m3>{_MON})\.?(?:\s+(?P<y3>\d{{4}}))?)(?=\s)",
    re.I,
)
SIGNED_AMOUNT = re.compile(
    r"(?<![\d.,])(?P<neg>-)?\s?R?\s?(?P<int>\d{1,3}(?:[ ,]\d{3})+|\d+)[.,](?P<cents>\d{2})(?![\d])"
    r"(?:\s?(?P<crdr>CR|DR)\b)?",
    re.I,
)


@dataclass
class Txn:
    when: tuple[int | None, int, int]  # (year or None, month, day)
    amount: float
    balance: float
    line: int


def _amounts(text: str) -> list[float]:
    out = []
    for m in SIGNED_AMOUNT.finditer(text):
        value = float(re.sub(r"[ ,]", "", m.group("int")) + "." + m.group("cents"))
        if m.group("neg") or (m.group("crdr") or "").upper() == "DR":
            value = -value
        out.append(value)
    return out


def _date_parts(m: re.Match) -> tuple[int | None, int, int] | None:
    try:
        if m.group("y1"):
            return int(m.group("y1")), int(m.group("m1")), int(m.group("d1"))
        if m.group("d2"):
            y = m.group("y2")
            year = (int(y) + 2000 if len(y) == 2 else int(y)) if y else None
            return year, int(m.group("m2")), int(m.group("d2"))
        mon = m.group("m3").upper()
        return (int(m.group("y3")) if m.group("y3") else None,
                MONTHS.get(mon[:4], MONTHS.get(mon[:3])), int(m.group("d3")))
    except (TypeError, ValueError):
        return None


def parse_transactions(text: str) -> list[Txn]:
    """Lines that start with a date and end with an amount and a running balance.

    OCR of photos reads the page in several passes, so the same transaction can
    appear more than once; a repeat (same date, amount and balance) is dropped.
    """
    txns = []
    seen: set[tuple] = set()
    for i, line in enumerate(normalise(text).splitlines()):
        m = DATE_AT_START.match(line)
        if not m:
            continue
        when = _date_parts(m)
        if not when or not (1 <= when[1] <= 12 and 1 <= when[2] <= 31):
            continue
        amounts = _amounts(line[m.end():])
        if len(amounts) >= 2:
            key = (when, amounts[-2], amounts[-1])
            if key in seen:
                continue
            seen.add(key)
            txns.append(Txn(when=when, amount=amounts[-2], balance=amounts[-1], line=i))
    return txns


def _labelled_amount(text: str, labels: list[str]) -> float | None:
    for line in normalise(text).splitlines():
        for label in labels:
            m = re.search(rf"\b{label}\b", line)
            if m:
                found = _amounts(line[m.end():])
                if found:
                    return found[0]
    return None


def detect_bank(text: str) -> str | None:
    upper = normalise(text)
    for alias, bank in BANK_ALIASES.items():
        if re.search(rf"\b{alias}\b", upper):
            return bank
    for bank in UNIVERSAL_BRANCH_CODES:
        if re.search(rf"\b{bank}\b", upper):
            return bank
    return None


def bank_statement_rules(text: str, today: date, exact_text: bool,
                         ocr_confidence: float | None) -> list[Finding]:
    findings: list[Finding] = []
    upper = normalise(text)

    # ---- structure and issuer
    bank = detect_bank(text)
    terms = contains_any(text, STATEMENT_TERMS)
    if bank and len(terms) >= 2:
        findings.append(Finding(id="bs_structure", title="Bank statement recognised", status="pass",
                                category="content", detail=f"Issued by {bank.title()}, with standard "
                                f"statement sections ({', '.join(t.title() for t in terms[:3])})."))
    else:
        findings.append(Finding(id="bs_structure", title="Bank or statement layout not recognised",
                                status="warn", category="content", points=15,
                                detail="The bank name or standard statement sections (opening and "
                                       "closing balance, account number) were not clearly found."))

    # ---- branch code
    m = re.search(r"\bBRANCH\s*(?:CODE|NO\.?|NUMBER)?\W{0,3}(\d{6})\b", upper)
    if m and bank:
        code = m.group(1)
        owner = next((b for b, c in UNIVERSAL_BRANCH_CODES.items() if c == code), None)
        if owner and owner != bank:
            findings.append(Finding(
                id="bs_branch", title="Branch code belongs to a different bank", status="fail",
                category="consistency", points=40,
                detail=f"The statement says {bank.title()} but branch code {code} is the universal "
                       f"code of {owner.title()}."))
        elif code == UNIVERSAL_BRANCH_CODES.get(bank):
            findings.append(Finding(id="bs_branch", title="Branch code matches the bank", status="pass",
                                    category="consistency",
                                    detail=f"{code} is {bank.title()}'s universal branch code."))
        else:
            findings.append(Finding(id="bs_branch", title="Branch code not checked", status="info",
                                    category="consistency",
                                    detail=f"{code} is not a universal branch code, so it could not be "
                                           "matched to the bank."))

    # ---- running balance arithmetic
    txns = parse_transactions(text)
    opening = _labelled_amount(text, ["OPENING BALANCE", "BALANCE BROUGHT FORWARD", "BROUGHT FORWARD"])
    closing = _labelled_amount(text, ["CLOSING BALANCE", "BALANCE CARRIED FORWARD", "CARRIED FORWARD"])
    confident = exact_text or (ocr_confidence is not None and ocr_confidence >= 80)

    if len(txns) < 2:
        findings.append(Finding(
            id="bs_balance", title="Transactions could not be read", status="warn",
            category="consistency", points=15,
            detail="Too few transaction lines with an amount and a running balance were found to "
                   "check the arithmetic."))
    else:
        previous = opening
        bad: list[tuple[Txn, float]] = []  # (transaction, balance before it)
        for t in txns:
            if previous is not None and abs(abs(t.balance - previous) - abs(t.amount)) > TOLERANCE:
                bad.append((t, previous))
            previous = t.balance
        checked = len(txns) - (0 if opening is not None else 1)
        if bad:
            first, before = bad[0]
            expected = before + first.amount
            findings.append(Finding(
                id="bs_balance", title="Running balance does not add up", status="fail",
                category="consistency", points=60 if confident else 40, critical=confident,
                detail=f"{len(bad)} of {checked} transactions do not change the balance by their "
                       f"amount. First: {rand(before)} {'+' if first.amount >= 0 else '−'} "
                       f"{rand(abs(first.amount))} should give {rand(expected)}, but the statement "
                       f"shows {rand(first.balance)}. Bank systems calculate this automatically, so "
                       "this usually means amounts or balances were edited."
                       + ("" if confident else " The text was hard to read, so rescan to rule out a "
                          "reading error.")))
        else:
            findings.append(Finding(
                id="bs_balance", title="Running balance adds up", status="pass",
                category="consistency",
                detail=f"All {checked} transactions change the balance by exactly their amount."))

        if closing is not None and abs(closing - txns[-1].balance) > TOLERANCE:
            findings.append(Finding(
                id="bs_closing", title="Closing balance does not match the transactions",
                status="fail", category="consistency", points=35,
                detail=f"The last transaction leaves {rand(txns[-1].balance)}, but the closing "
                       f"balance shows {rand(closing)}."))
        elif closing is not None:
            findings.append(Finding(id="bs_closing", title="Closing balance matches", status="pass",
                                    category="consistency",
                                    detail=f"Closing balance {rand(closing)} matches the last transaction."))

        # ---- dates
        order = [(t.when[1], t.when[2]) if t.when[0] is None else (t.when[0] * 100 + t.when[1], t.when[2])
                 for t in txns]
        # Year-less dates can roll over Dec -> Jan; only flag clear backwards jumps within a year.
        backwards = sum(1 for a, b in zip(order, order[1:])
                        if b < a and not (a[0] % 100 == 12 and b[0] % 100 == 1))
        if backwards:
            findings.append(Finding(
                id="bs_dates", title="Transactions are out of date order", status="warn",
                category="consistency", points=20,
                detail=f"{backwards} transaction{'s' if backwards != 1 else ''} appear before an "
                       "earlier date. Statements list transactions in date order."))

    # ---- statement date / period
    stated = find_date_near(text, [r"STATEMENT DATE", r"DATE OF STATEMENT", r"PERIOD.{0,30}?\bTO\b"],
                            window=40)
    if stated is None:
        # Fall back to the latest fully dated transaction.
        full = []
        for t in txns:
            if t.when[0]:
                try:
                    full.append(date(*t.when))
                except ValueError:
                    pass
        stated = max(full) if full else None
    if stated is None:
        findings.append(Finding(id="bs_date", title="Statement date not found", status="warn",
                                category="content", points=10,
                                detail="No statement date or period end was detected."))
    elif stated > today + timedelta(days=3):
        findings.append(Finding(id="bs_date", title="Statement is dated in the future", status="fail",
                                category="consistency", points=35,
                                detail=f"The statement is dated {stated.isoformat()}, after today."))
    elif months_between(stated, today) > 3:
        findings.append(Finding(id="bs_date", title="Statement is older than three months",
                                status="warn", category="content", points=15,
                                detail=f"Dated {stated.isoformat()}. Most applications require "
                                       "statements from the last three months."))
    else:
        findings.append(Finding(id="bs_date", title="Statement is recent", status="pass",
                                category="content", detail=f"Dated {stated.isoformat()}."))
    return findings
