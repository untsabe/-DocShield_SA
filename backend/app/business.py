"""Invoice, supplier-letter and contract rules: the red flags of invoice fraud and
Business Email Compromise (BEC).

The classic attack is a genuine-looking invoice or letter from a real supplier
with new bank details, pressure to pay quickly, and a request not to check by
phone. These rules look for exactly that, plus invoice arithmetic, branch codes
that belong to a different bank, crypto/gift-card payment requests and
lookalike email domains.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from . import links as linkmod
from .bank_statement import UNIVERSAL_BRANCH_CODES, detect_bank
from .models import DocumentType, Finding
from .validators.dates import find_date_near
from .validators.text import contains_any, normalise, parse_amounts, rand

VAT_RATE = 0.15
TOLERANCE = 0.05  # rand

BUSINESS_TYPES = {DocumentType.INVOICE, DocumentType.SUPPLIER_LETTER, DocumentType.CONTRACT,
                  DocumentType.OTHER}

INVOICE_TERMS = ["INVOICE", "TAX INVOICE", "INVOICE NO", "INVOICE NUMBER", "AMOUNT DUE", "TOTAL",
                 "VAT", "DUE DATE", "BILL TO", "SUBTOTAL", "QUANTITY", "QTY", "DESCRIPTION"]

BANK_CHANGE = [
    r"\b(new|updated?|changed?|amended|revised|different|alternative)\s+(bank(ing)?|account|payment)\s+"
    r"(details|information|info|account|particulars)",
    r"\bchange\s+(of|in|to)\s+(our\s+)?(bank(ing)?|account|payment)\s+(details|information|account)",
    r"\b(bank(ing)?\s+details|bank\s+account|account\s+details|account)\s+(has|have)\s+(\w+\s+){0,2}?"
    r"(been\s+)?(changed|updated|moved|closed)",
    r"\b(use|pay\s+(in)?to|deposit\s+(in)?to|transfer\s+(in)?to)\s+(the|our|this)\s+new\s+(bank\s+)?account",
    r"\b(do\s+not|don'?t|no\s+longer|stop)\s+(pay|paying|use|make\s+(any\s+)?payments?|deposit)\b.{0,30}"
    r"\b(old|previous|usual|former|existing)\s+(account|bank)",
    r"\bpay(ment)?s?\s+(in)?to\s+(the|our)\s+new\s+(bank\s+)?account",
    r"\bupdate\s+(your|the)\s+(records|vendor|supplier|creditor)\s*(records|master|file|details)?\b"
    r".{0,40}\b(bank|account)",
]
URGENCY = {
    "urgent": r"\burgent(ly)?\b",
    "immediately": r"\bimmediate(ly)?\b",
    "within hours": r"\bwithin\s+(24|48|12|2|few)\s+hours\b",
    "today": r"\b(today|by\s+close\s+of\s+business|before\s+\d{1,2}\s*(:\d{2})?\s*(am|pm)|end\s+of\s+day)\b",
    "final notice": r"\bfinal\s+(notice|demand|reminder|warning)\b",
    "overdue": r"\b(overdue|past\s+due|in\s+arrears)\b",
    "threat of suspension": r"\b(suspend(ed)?|suspension|disconnect(ed|ion)?|blacklist(ed)?|cut\s+off)\b",
    "legal threat": r"\b(legal\s+action|handed\s+over|attorneys?|debt\s+collect(or|ion)s?|summons)\b",
    "act now": r"\b(act\s+now|time[-\s]sensitive|as\s+a\s+matter\s+of\s+urgency|without\s+delay|asap)\b",
}
SECRECY = [
    r"\bkeep\s+(this|it)\s+(confidential|private|between\s+us|quiet)\b",
    r"\b(do\s+not|don'?t|please\s+do\s+not)\s+(call|phone|ring|contact|discuss|tell|copy|cc)\b",
    r"\bonly\s+(communicate|correspond|reply|respond|contact\s+(us|me))\s+(by|via|through)\s+e-?mail\b",
    r"\b(i\s+am|i'?m)\s+(in\s+a\s+meeting|travell?ing|unavailable|out\s+of\s+the\s+office|on\s+leave)\b",
    r"\b(phone|telephone)\s+lines?\s+(are|is)\s+(down|not\s+working|unavailable)\b",
    r"\bno\s+need\s+to\s+(call|phone|ring|contact\s+us|confirm|verify|check)\b",
    r"\b(do\s+not|don'?t|no\s+need\s+to)\s+(verify|confirm|check)\s+(this|these|the|with)\b",
    r"\b(skip|bypass|do\s+not\s+follow|don'?t\s+follow)\s+(your|the|our)?\s*(usual|normal|standard|regular)?\s*"
    r"(approval|verification|sign[-\s]?off|payment)\s+(process|procedure|steps?|checks?)",
]
CRYPTO = [
    (r"\b(bitcoin|btc|usdt|tether|ethereum|crypto(currency)?\s+wallet|wallet\s+address)\b", "cryptocurrency"),
    (r"\b(bc1[a-z0-9]{25,59}|0x[a-f0-9]{40})\b", "a crypto wallet address"),
    (r"\b(gift\s*cards?|google\s+play\s+cards?|itunes\s+cards?|steam\s+cards?|vouchers?\s+codes?)\b",
     "gift cards"),
]
COMPANY_WORDS = re.compile(r"\((PTY|Pty)\)\s*(LTD|Ltd)|\bCC\b|\bLTD\b|\bINC\b|\bCOMPANY\b|\bTRADING\b", re.I)


def _first(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.I | re.S) for p in patterns)


def _line_amount(lines: list[str], test) -> float | None:
    for line in lines:
        if test(line):
            amounts = parse_amounts(line)
            if amounts:
                return amounts[-1]
    return None


def invoice_totals(text: str) -> tuple[float | None, float | None, float | None]:
    lines = normalise(text).splitlines()
    sub = _line_amount(lines, lambda l: re.search(r"\bSUB[-\s]?TOTAL\b|\bTOTAL\s+EXCL", l)
                       or re.search(r"\bAMOUNT\s+EXCL", l))
    vat = _line_amount(lines, lambda l: re.search(r"\bVAT\b", l) and not re.search(
        r"\b(EXCL|INCL|NO|NUMBER|REG|REGISTRATION)\b", l) and not re.search(r"\bTOTAL\b", l))
    total = _line_amount(lines, lambda l: re.search(r"\bTOTAL\s+(INCL|DUE|PAYABLE)|\bAMOUNT\s+(DUE|PAYABLE)\b|"
                                                    r"\bBALANCE\s+DUE\b|\bTOTAL\s+AMOUNT\b", l))
    if total is None:
        total = _line_amount(lines, lambda l: re.search(r"^\s*TOTAL\b(?!\s+EXCL)", l)
                             and not re.search(r"SUB", l))
    return sub, vat, total


def _invoice_checks(text: str, today: date) -> list[Finding]:
    out: list[Finding] = []
    terms = contains_any(text, INVOICE_TERMS)
    if len(terms) >= 3:
        out.append(Finding(id="inv_structure", title="Invoice structure recognised", status="pass",
                           category="content", detail=f"Found {', '.join(terms[:5]).lower()}."))
    else:
        out.append(Finding(id="inv_structure", title="Invoice details not clearly found", status="warn",
                           category="content", points=10,
                           detail="The usual invoice sections (invoice number, totals, VAT, due date) "
                                  "weren't clearly found."))

    sub, vat, total = invoice_totals(text)
    if sub is not None and vat is not None and total is not None:
        if abs(sub + vat - total) > TOLERANCE:
            out.append(Finding(
                id="inv_totals", title="Invoice totals don't add up", status="fail", category="consistency",
                points=35, detail=f"{rand(sub)} + VAT {rand(vat)} should give {rand(sub + vat)}, but the "
                                  f"invoice asks for {rand(total)}."))
        else:
            out.append(Finding(id="inv_totals", title="Invoice totals add up", status="pass",
                               category="consistency",
                               detail=f"Subtotal plus VAT equals the total of {rand(total)}."))
        if sub > 0 and vat > 0 and abs(vat - sub * VAT_RATE) > max(1.0, sub * 0.005):
            out.append(Finding(
                id="inv_vat", title="VAT is not 15%", status="warn", category="consistency", points=20,
                detail=f"VAT on {rand(sub)} should be {rand(sub * VAT_RATE)} at South Africa's 15% rate, "
                       f"but the invoice shows {rand(vat)}."))
    elif sub is not None and total is not None and vat is None and total + TOLERANCE < sub:
        out.append(Finding(id="inv_totals", title="Total is less than the subtotal", status="warn",
                           category="consistency", points=20,
                           detail=f"The total {rand(total)} is lower than the subtotal {rand(sub)}."))

    upper = normalise(text)
    m = re.search(r"\bVAT\s*(REG(ISTRATION)?\.?\s*)?(NO|NUMBER|NUM|#)\.?\s*:?\s*(\d[\d ]{4,15})", upper)
    if m:
        digits = re.sub(r"\D", "", m.group(4))
        if len(digits) == 10 and digits.startswith("4"):
            out.append(Finding(id="inv_vat_number", title="VAT number format is valid", status="pass",
                               category="validation",
                               detail="South African VAT numbers have 10 digits and start with 4."))
        else:
            out.append(Finding(
                id="inv_vat_number", title="VAT number format is invalid", status="warn",
                category="validation", points=15,
                detail="South African VAT numbers have 10 digits and start with 4. Check the supplier "
                       "on SARS's VAT vendor search."))

    issued = find_date_near(text, [r"INVOICE DATE", r"DATE OF ISSUE", r"ISSUE DATE", r"TAX INVOICE DATE",
                                   r"\bDATE\b"], window=40)
    if issued and issued > today + timedelta(days=3):
        out.append(Finding(id="inv_date", title="Invoice is dated in the future", status="warn",
                           category="consistency", points=15,
                           detail=f"The invoice is dated {issued.isoformat()}, which is after today."))
    return out


def _name(bank: str) -> str:
    return bank if len(bank) <= 4 else bank.title().replace("Tymebank", "TymeBank")


def _bank_details(text: str) -> list[Finding]:
    out: list[Finding] = []
    upper = normalise(text)
    bank = detect_bank(text)
    code_m = re.search(r"\bBRANCH\s*(CODE)?\s*(NO\.?|NUMBER)?\s*:?\s*(\d{6})\b", upper)
    acc_m = re.search(r"\bACC(OUN)?T?\.?\s*(NO\.?|NUMBER|NUM|#)?\s*:?\s*(\d[\d ]{6,18}\d)\b", upper)
    if bank and code_m:
        code = code_m.group(3)
        owner = next((b for b, c in UNIVERSAL_BRANCH_CODES.items() if c == code), None)
        if owner and owner != bank:
            out.append(Finding(
                id="biz_branch", title="Branch code belongs to a different bank", status="fail",
                category="consistency", points=35,
                detail=f"The payment details name {_name(bank)}, but {code} is {_name(owner)}'s "
                       "universal branch code. Fraudsters often change the bank name and forget the code."))
        elif owner == bank:
            out.append(Finding(id="biz_branch", title="Branch code matches the bank", status="pass",
                               category="consistency",
                               detail=f"{code} is {_name(bank)}'s universal branch code."))
    if acc_m or code_m:
        out.append(Finding(
            id="biz_payment_details", title="Payment details found", status="info", category="content",
            detail="This document tells you where to pay. Before the first payment, or after any change, "
                   "confirm these details by phoning the supplier on a number you already have."))
    return out


def business_rules(text: str, doc_type: DocumentType, today: date,
                   domains: list[str], exact_text: bool = True) -> list[Finding]:
    out: list[Finding] = []
    flat = re.sub(r"\s+", " ", text)

    if doc_type == DocumentType.INVOICE:
        out += _invoice_checks(text, today)
    out += _bank_details(text)

    if _first(BANK_CHANGE, flat):
        out.append(Finding(
            id="biz_bank_change", title="Asks you to pay into new bank details", status="fail",
            category="content", points=35,
            detail="The document says the bank details have changed. This is the most common invoice-fraud "
                   "trick: criminals send a real-looking invoice or letter with their own account number. "
                   "Phone the supplier on a number you already have (not one in this document) before paying."))
    else:
        out.append(Finding(id="biz_bank_change", title="No request to change bank details", status="pass",
                           category="content", detail="Nothing asks you to pay into a new or different account."))

    pressure = [label for label, p in URGENCY.items() if re.search(p, flat, re.I)]
    if len(pressure) >= 2:
        out.append(Finding(
            id="biz_urgency", title="Pressure to act quickly", status="warn", category="content",
            points=15 if len(pressure) == 2 else 25,
            detail=f"Uses pressure language ({', '.join(pressure)}). Scammers rush people so they don't "
                   "stop to check."))

    if _first(SECRECY, flat):
        out.append(Finding(
            id="biz_secrecy", title="Discourages you from checking", status="warn", category="content",
            points=25,
            detail="Asks you to keep this confidential, not to phone, or to reply only by email. Genuine "
                   "suppliers don't mind you calling to confirm."))
    if not pressure[1:] and not _first(SECRECY, flat):
        out.append(Finding(id="biz_pressure_ok", title="No pressure or secrecy language", status="pass",
                           category="content", detail="No urgency, threats or requests to avoid checking."))

    crypto = [label for p, label in CRYPTO if re.search(p, flat, re.I)]
    if crypto:
        out.append(Finding(
            id="biz_crypto", title="Asks for payment in crypto or gift cards", status="fail",
            category="content", points=45,
            detail=f"Mentions {', '.join(dict.fromkeys(crypto))}. Real businesses invoice for EFT or card "
                   "payments; crypto and gift-card payments can't be reversed and are a hallmark of scams."))

    mail_domains = linkmod.find_email_domains(text)
    free = [d for d in mail_domains if d in linkmod.FREE_MAIL]
    if free and COMPANY_WORDS.search(text):
        out.append(Finding(
            id="biz_free_email", title="Business contact uses a free email address", status="warn",
            category="content", points=10,
            detail=f"A registered business lists a {free[0]} address. That's common for small suppliers, but "
                   "it is also easy for criminals to create, so confirm it with the supplier."))

    # OCR misreads (l/1, o/0) would look like lookalike domains, so photos skip this check.
    pairs = linkmod.lookalike_pairs(list(domains) + mail_domains) if exact_text else []
    if pairs:
        a, b = pairs[0]
        out.append(Finding(
            id="biz_lookalike_domain", title="Two almost identical web addresses", status="fail",
            category="security", points=45,
            detail=f"The document uses both '{a}' and '{b}'. They differ by only a character or two, the "
                   "classic trick for making a criminal's email or website look like the real supplier's."))
    imp = [(d, linkmod.impersonated_brand(d)) for d in mail_domains]
    for d, hit in imp:
        if hit:
            out.append(Finding(
                id="biz_email_impersonation", title=f"Email address imitates {hit[0]}", status="fail",
                category="security", points=45,
                detail=f"The email domain '{d}' {hit[1]}. Don't reply or pay until you have checked with "
                       f"{hit[0]} directly."))
            break
    return out
