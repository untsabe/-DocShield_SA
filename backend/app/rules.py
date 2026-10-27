"""Document-specific rule sets. Each takes OCR text and returns findings.

Rules are deterministic: the same text always gives the same findings.
SA ID validation is only forced on identity documents; on payslips and
proof-of-address documents an ID number is checked only if one is present.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from .models import Finding
from .validators.dates import find_date_near, find_dates, months_between
from .validators.sa_id import find_id_candidates, validate_sa_id
from .validators.text import amount_after_label, contains_any, normalise, rand

# ---------------------------------------------------------------- SA ID


ID_HEADINGS = [
    "REPUBLIC OF SOUTH AFRICA", "SOUTH AFRICA", "NATIONAL IDENTITY CARD", "IDENTITY CARD",
    "IDENTITY NUMBER", "IDENTITY DOCUMENT", "ID NO", "SURNAME", "NAMES", "COUNTRY OF BIRTH",
    "DATE OF BIRTH", "NATIONALITY", "RSA",
]
DOB_LABELS = [r"DATE OF BIRTH", r"BIRTH DATE", r"\bDOB\b", r"GEBOORTEDATUM", r"BIRTH"]


def sa_id_rules(text: str, ocr_confidence: float | None, today: date) -> list[Finding]:
    findings: list[Finding] = []
    upper = normalise(text)

    headings = contains_any(text, ID_HEADINGS)
    if len(headings) >= 2:
        findings.append(Finding(
            id="id_layout", title="Expected ID wording found", status="pass",
            category="content",
            detail=f"Found standard labels such as {', '.join(h.title() for h in headings[:3])}.",
        ))
    else:
        findings.append(Finding(
            id="id_layout", title="Expected ID wording not found", status="warn",
            category="content", points=15,
            detail="Standard labels (e.g. 'Republic of South Africa', 'Surname') were not "
                   "detected. The photo may be unclear, or this may not be an SA ID.",
        ))

    candidates = find_id_candidates(text)
    if not candidates:
        findings.append(Finding(
            id="id_number_found", title="ID number could not be read", status="warn",
            category="validation", points=30,
            detail="No 13-digit ID number was detected. Use a sharper photo with the number "
                   "clearly visible.",
        ))
        return findings

    primary = validate_sa_id(candidates[0], today)
    valid_others = [c for c in candidates[1:] if validate_sa_id(c, today).is_valid]
    if primary.is_valid and valid_others:
        findings.append(Finding(
            id="id_multiple", title="Different ID numbers on one document", status="warn",
            category="consistency", points=25,
            detail=f"More than one valid ID number was found ({primary.masked} and "
                   f"{validate_sa_id(valid_others[0]).masked}).",
        ))

    # Structure: date, citizenship digit
    if primary.date_ok and primary.citizenship_ok:
        findings.append(Finding(
            id="id_format", title="SA ID number format is valid", status="pass",
            category="validation",
            detail=f"{primary.masked}: 13 digits, valid date of birth, "
                   f"{primary.gender.lower()} gender code, {primary.citizenship.lower()}.",
        ))
    else:
        findings.append(Finding(
            id="id_format", title="SA ID number format is invalid", status="fail",
            category="validation", points=60, critical=True,
            detail=f"{primary.masked}: " + "; ".join(
                e for e in primary.errors if "Checksum" not in e) + ".",
        ))

    # Checksum. OCR misreads can break a checksum, so only treat it as
    # critical when the text was read with reasonable confidence.
    if primary.checksum_ok:
        findings.append(Finding(
            id="id_checksum", title="ID checksum passed", status="pass", category="validation",
            detail="The last digit matches the Luhn checksum of the first 12 digits.",
        ))
    else:
        confident = ocr_confidence is None or ocr_confidence >= 65
        findings.append(Finding(
            id="id_checksum", title="ID checksum failed", status="fail", category="validation",
            points=60 if confident else 40, critical=confident,
            detail="The last digit does not match the checksum of the first 12 digits. "
                   "Genuine SA ID numbers always pass this check."
                   + ("" if confident else " The text was hard to read, so rescan with a "
                      "clearer photo to rule out a reading error."),
        ))

    # Printed date of birth vs ID number
    if primary.date_of_birth:
        printed = find_date_near(text, DOB_LABELS)
        if printed is None:
            # Unlabelled: accept any printed date that matches the ID number.
            if any(d == primary.date_of_birth for d, _ in find_dates(text)):
                printed = primary.date_of_birth
        if printed is None:
            findings.append(Finding(
                id="id_dob", title="Printed date of birth not found", status="info",
                category="consistency",
                detail="Could not read a printed date of birth to compare with the ID number.",
            ))
        elif printed == primary.date_of_birth:
            findings.append(Finding(
                id="id_dob", title="Printed date of birth matches ID number", status="pass",
                category="consistency",
                detail=f"Both show {printed.isoformat()}.",
            ))
        else:
            findings.append(Finding(
                id="id_dob", title="Printed date of birth differs from ID number",
                status="fail", category="consistency", points=40,
                detail=f"ID number gives {primary.date_of_birth.isoformat()}, printed date "
                       f"of birth reads {printed.isoformat()}.",
            ))

    # Printed sex vs gender digits
    m = re.search(r"\b(?:SEX|GENDER)\b\W{0,5}(MALE|FEMALE|M|F)\b", upper)
    if m and primary.gender:
        printed_sex = "Male" if m.group(1).startswith("M") else "Female"
        if printed_sex == primary.gender:
            findings.append(Finding(
                id="id_sex", title="Printed sex matches ID number", status="pass",
                category="consistency", detail=f"Both indicate {printed_sex.lower()}.",
            ))
        else:
            findings.append(Finding(
                id="id_sex", title="Printed sex differs from ID number", status="fail",
                category="consistency", points=30,
                detail=f"ID number indicates {primary.gender.lower()}, printed sex reads "
                       f"{printed_sex.lower()}.",
            ))

    # Citizenship status vs citizenship digit
    if re.search(r"\bSTATUS\b\W{0,5}CITIZEN\b", upper) and primary.citizenship_ok:
        if primary.id_number[10] == "0":
            findings.append(Finding(
                id="id_status", title="Citizenship status matches ID number", status="pass",
                category="consistency", detail="Printed status and ID number both show citizen.",
            ))
        else:
            findings.append(Finding(
                id="id_status", title="Citizenship status differs from ID number",
                status="warn", category="consistency", points=20,
                detail=f"Printed status is 'Citizen' but the ID number indicates "
                       f"{primary.citizenship.lower()}.",
            ))
    elif "SOUTH AFRICA" in upper and re.search(r"NATIONALITY", upper):
        findings.append(Finding(
            id="id_nationality", title="Nationality details found", status="pass",
            category="content", detail="'South African' nationality text was detected.",
        ))
    return findings


# ---------------------------------------------------------------- shared


def optional_id_check(text: str, today: date) -> list[Finding]:
    """For non-ID documents: validate an ID number only if one is printed."""
    candidates = find_id_candidates(text)
    if not candidates:
        return []
    v = validate_sa_id(candidates[0], today)
    if v.is_valid:
        return [Finding(
            id="doc_id_number", title="Printed ID number is structurally valid", status="pass",
            category="validation", detail=f"{v.masked} passed format and checksum checks.",
        )]
    return [Finding(
        id="doc_id_number", title="Printed ID number failed validation", status="warn",
        category="validation", points=20,
        detail=f"A 13-digit number ({v.masked}) failed SA ID checks: {'; '.join(v.errors)}. "
               "It may be a different reference number or a reading error.",
    )]


def _future(d: date, today: date) -> bool:
    return d > today + timedelta(days=3)


# ---------------------------------------------------------------- payslip


PAYSLIP_TERMS = [
    "PAYSLIP", "PAY SLIP", "SALARY", "EARNINGS", "DEDUCTIONS", "NET PAY", "GROSS",
    "PAYE", "UIF", "BASIC", "EMPLOYEE", "EMPLOYER", "TAX", "PERIOD",
]
GROSS_LABELS = [r"GROSS PAY", r"GROSS EARNINGS", r"GROSS SALARY", r"TOTAL EARNINGS",
                r"GROSS REMUNERATION", r"GROSS"]
DEDUCTION_LABELS = [r"TOTAL DEDUCTIONS", r"DEDUCTIONS TOTAL", r"TOTAL DEDUCTION"]
NET_LABELS = [r"NETT? PAY", r"NETT? SALARY", r"NETT? AMOUNT", r"NETT? INCOME", r"TAKE HOME"]
PAY_DATE_LABELS = [r"PAY DATE", r"PAYMENT DATE", r"DATE PAID", r"PERIOD END(?:ING)?",
                   r"PAY PERIOD", r"PERIOD", r"DATE"]
UIF_RATE = 0.01
UIF_MONTHLY_CAP = 177.12  # 1% of the R17 712 monthly earnings ceiling


def payslip_rules(text: str, today: date) -> list[Finding]:
    findings: list[Finding] = []
    terms = contains_any(text, PAYSLIP_TERMS)
    if len(terms) >= 4:
        findings.append(Finding(
            id="ps_structure", title="Payslip structure recognised", status="pass",
            category="content",
            detail=f"Found typical payslip sections ({', '.join(t.title() for t in terms[:4])}).",
        ))
    else:
        findings.append(Finding(
            id="ps_structure", title="Payslip sections not clearly found", status="warn",
            category="content", points=15,
            detail="Few standard payslip terms (earnings, deductions, net pay) were detected.",
        ))

    gross = amount_after_label(text, GROSS_LABELS)
    deductions = amount_after_label(text, DEDUCTION_LABELS)
    net = amount_after_label(text, NET_LABELS)

    if gross is not None and net is not None:
        if net > gross + 0.01:
            findings.append(Finding(
                id="ps_net_gt_gross", title="Net pay is higher than gross pay", status="fail",
                category="consistency", points=45,
                detail=f"Net pay {rand(net)} exceeds gross pay {rand(gross)}, which is not "
                       "possible on a standard payslip.",
            ))
        elif deductions is not None:
            expected = gross - deductions
            if abs(expected - net) <= max(1.0, 0.005 * gross):
                findings.append(Finding(
                    id="ps_totals", title="Payslip totals add up", status="pass",
                    category="consistency",
                    detail=f"Gross {rand(gross)} minus deductions {rand(deductions)} equals "
                           f"net pay {rand(net)}.",
                ))
            else:
                findings.append(Finding(
                    id="ps_totals", title="Payslip totals do not add up", status="fail",
                    category="consistency", points=40,
                    detail=f"Gross {rand(gross)} minus deductions {rand(deductions)} is "
                           f"{rand(expected)}, but net pay shows {rand(net)}.",
                ))
        else:
            findings.append(Finding(
                id="ps_totals", title="Total deductions not found", status="info",
                category="consistency",
                detail=f"Gross {rand(gross)} and net {rand(net)} found, but no total "
                       "deductions line to reconcile them.",
            ))
    else:
        findings.append(Finding(
            id="ps_totals", title="Pay amounts could not be read", status="warn",
            category="consistency", points=15,
            detail="Gross and net pay amounts were not both detected, so totals could not "
                   "be checked.",
        ))

    uif = amount_after_label(text, [r"UIF"])
    if uif is not None and gross is not None and gross > 0:
        expected_uif = min(gross * UIF_RATE, UIF_MONTHLY_CAP)
        if abs(uif - expected_uif) <= max(2.0, 0.1 * expected_uif):
            findings.append(Finding(
                id="ps_uif", title="UIF deduction is consistent", status="pass",
                category="consistency",
                detail=f"UIF of {rand(uif)} matches the expected 1% (capped at "
                       f"{rand(UIF_MONTHLY_CAP)}).",
            ))
        else:
            findings.append(Finding(
                id="ps_uif", title="UIF deduction looks unusual", status="warn",
                category="consistency", points=15,
                detail=f"UIF of {rand(uif)} differs from the expected {rand(expected_uif)} "
                       "(1% of earnings, capped). Some payroll setups differ, so review it.",
            ))

    pay_date = find_date_near(text, PAY_DATE_LABELS, window=40)
    if pay_date is None:
        dates = [d for d, _ in find_dates(text)]
        pay_date = max(dates) if dates else None
    if pay_date is None:
        findings.append(Finding(
            id="ps_date", title="Pay date not found", status="warn", category="content",
            points=10, detail="No pay date or pay period was detected.",
        ))
    elif _future(pay_date, today):
        findings.append(Finding(
            id="ps_date", title="Pay date is in the future", status="fail",
            category="consistency", points=35,
            detail=f"The payslip is dated {pay_date.isoformat()}, which is after today.",
        ))
    elif months_between(pay_date, today) > 3:
        findings.append(Finding(
            id="ps_date", title="Payslip is not recent", status="warn", category="content",
            points=10,
            detail=f"Dated {pay_date.isoformat()}, more than three months ago.",
        ))
    else:
        findings.append(Finding(
            id="ps_date", title="Payslip is recent", status="pass", category="content",
            detail=f"Dated {pay_date.isoformat()}.",
        ))

    findings += optional_id_check(text, today)
    return findings


# ---------------------------------------------------------------- proof of address


ISSUER_TERMS = {
    "Municipal account": ["MUNICIPALITY", "METROPOLITAN", "METRO", "RATES", "CITY OF",
                          "MUNICIPAL"],
    "Utility account": ["ESKOM", "ELECTRICITY", "WATER", "PREPAID", "KWH", "UTILITY"],
    "Bank statement": ["BANK", "STATEMENT", "ACCOUNT NUMBER", "BRANCH CODE",
                       "ABSA", "FNB", "NEDBANK", "CAPITEC", "STANDARD BANK", "INVESTEC",
                       "TYMEBANK", "DISCOVERY"],
    "Telecoms account": ["TELKOM", "VODACOM", "MTN", "CELL C", "RAIN"],
    "Lease or insurance document": ["LEASE", "INSURANCE", "POLICY", "TENANT", "LESSEE"],
}
STREET_RE = re.compile(
    r"\b\d{1,5}[A-Z]?\s+[A-Z][A-Z' -]{2,}\s(?:STREET|STR|ST|ROAD|RD|AVENUE|AVE|DRIVE|DR|"
    r"CRESCENT|CRES|LANE|LN|CLOSE|WAY|BOULEVARD|BLVD|PLACE|PL|CIRCLE|COURT|CT)\b"
)
POSTAL_RE = re.compile(r"(?:^|\s)(\d{4})\s*$", re.M)
PLACES = [
    "GAUTENG", "WESTERN CAPE", "EASTERN CAPE", "KWAZULU-NATAL", "KWAZULU NATAL",
    "FREE STATE", "LIMPOPO", "MPUMALANGA", "NORTH WEST", "NORTHERN CAPE", "JOHANNESBURG",
    "PRETORIA", "TSHWANE", "CAPE TOWN", "DURBAN", "ETHEKWINI", "SOWETO", "SANDTON",
    "PORT ELIZABETH", "GQEBERHA", "BLOEMFONTEIN", "EAST LONDON", "POLOKWANE", "MBOMBELA",
    "PIETERMARITZBURG", "KIMBERLEY", "RUSTENBURG", "MIDRAND", "CENTURION", "SOSHANGUVE",
    "KHAYELITSHA", "UMLAZI", "TEMBISA", "MAMELODI", "STELLENBOSCH",
]
STATEMENT_DATE_LABELS = [r"STATEMENT DATE", r"INVOICE DATE", r"DATE OF ISSUE",
                         r"ISSUE DATE", r"BILLING DATE", r"TAX INVOICE DATE", r"DATE ISSUED"]


def proof_of_address_rules(text: str, today: date) -> list[Finding]:
    findings: list[Finding] = []
    upper = normalise(text)

    issuer = None
    for kind, terms in ISSUER_TERMS.items():
        if contains_any(text, terms):
            issuer = kind
            break
    if issuer:
        findings.append(Finding(
            id="poa_issuer", title="Document type recognised", status="pass",
            category="content", detail=f"Looks like a {issuer.lower()}.",
        ))
    else:
        findings.append(Finding(
            id="poa_issuer", title="Issuer not recognised", status="warn", category="content",
            points=10,
            detail="No utility, municipal, bank, telecoms or lease wording was detected.",
        ))

    has_street = bool(STREET_RE.search(upper))
    has_postal = bool(POSTAL_RE.search(upper))
    has_place = bool(contains_any(text, PLACES))
    parts = [n for n, ok in (("street", has_street), ("town or province", has_place),
                             ("postal code", has_postal)) if ok]
    if len(parts) >= 2:
        findings.append(Finding(
            id="poa_address", title="Residential address found", status="pass",
            category="content", detail=f"Detected {', '.join(parts)}.",
        ))
    elif parts:
        findings.append(Finding(
            id="poa_address", title="Address only partly readable", status="warn",
            category="content", points=10,
            detail=f"Only a {parts[0]} was detected. Check the full address on the original.",
        ))
    else:
        findings.append(Finding(
            id="poa_address", title="No address detected", status="warn", category="content",
            points=25, detail="No street, town or postal code could be read.",
        ))

    stated = find_date_near(text, STATEMENT_DATE_LABELS, window=40)
    if stated is None:
        # Fall back to the latest date that is not a due date.
        due_positions = [m.end() for m in re.finditer(r"DUE", upper)]
        candidates = [d for d, pos in find_dates(text)
                      if not any(0 <= pos - dp <= 40 for dp in due_positions)
                      and not _future(d, today)]
        stated = max(candidates) if candidates else None
    if stated is None:
        findings.append(Finding(
            id="poa_date", title="Document date not found", status="warn", category="content",
            points=15, detail="No statement or issue date was detected.",
        ))
    elif _future(stated, today):
        findings.append(Finding(
            id="poa_date", title="Statement date is in the future", status="fail",
            category="consistency", points=35,
            detail=f"The document is dated {stated.isoformat()}, which is after today.",
        ))
    elif months_between(stated, today) > 3:
        findings.append(Finding(
            id="poa_date", title="Document is older than three months", status="warn",
            category="content", points=20,
            detail=f"Dated {stated.isoformat()}. Most organisations require proof of address "
                   "issued within the last three months.",
        ))
    else:
        findings.append(Finding(
            id="poa_date", title="Document is recent", status="pass", category="content",
            detail=f"Dated {stated.isoformat()}, within the last three months.",
        ))

    findings += optional_id_check(text, today)
    return findings
