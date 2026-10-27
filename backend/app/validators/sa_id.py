"""South African ID number validation.

Format: YYMMDD SSSS C A Z
  YYMMDD  date of birth
  SSSS    gender sequence (0000-4999 female, 5000-9999 male)
  C       citizenship (0 = SA citizen, 1 = permanent resident, 2 = refugee)
  A       historically a race digit, now usually 8 (not validated strictly)
  Z       Luhn checksum digit
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

ID_PATTERN = re.compile(r"(?<!\d)(\d{6}\s?\d{4}\s?\d{2}\s?\d)(?!\d)")


def luhn_valid(number: str) -> bool:
    if not number.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


@dataclass
class IdValidation:
    id_number: str
    format_ok: bool = False
    date_ok: bool = False
    citizenship_ok: bool = False
    checksum_ok: bool = False
    date_of_birth: date | None = None
    gender: str | None = None  # "Female" / "Male"
    citizenship: str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return self.format_ok and self.date_ok and self.citizenship_ok and self.checksum_ok

    @property
    def masked(self) -> str:
        n = self.id_number
        if len(n) != 13:
            return "•" * len(n)
        return f"{n[:6]} •••• •• {n[12]}"


CITIZENSHIP = {"0": "South African citizen", "1": "Permanent resident", "2": "Refugee"}


def infer_birth_date(yymmdd: str, today: date | None = None) -> date | None:
    today = today or date.today()
    yy, mm, dd = int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6])
    century = 2000 if 2000 + yy <= today.year else 1900
    try:
        dob = date(century + yy, mm, dd)
    except ValueError:
        return None
    if dob > today:
        return None
    return dob


def validate_sa_id(raw: str, today: date | None = None) -> IdValidation:
    number = re.sub(r"\s", "", raw)
    result = IdValidation(id_number=number)
    if not re.fullmatch(r"\d{13}", number):
        result.errors.append("ID number must contain exactly 13 digits")
        return result
    result.format_ok = True

    dob = infer_birth_date(number[:6], today)
    if dob is None:
        result.errors.append("First six digits are not a valid date of birth")
    else:
        result.date_ok = True
        result.date_of_birth = dob

    result.gender = "Female" if int(number[6:10]) < 5000 else "Male"

    if number[10] in CITIZENSHIP:
        result.citizenship_ok = True
        result.citizenship = CITIZENSHIP[number[10]]
    else:
        result.errors.append(f"Citizenship digit '{number[10]}' is not a recognised value")

    result.checksum_ok = luhn_valid(number)
    if not result.checksum_ok:
        result.errors.append("Checksum (last digit) does not match")
    return result


def find_id_candidates(text: str) -> list[str]:
    """Return 13-digit sequences found in OCR text, valid-checksum ones first."""
    seen: list[str] = []
    for m in ID_PATTERN.finditer(text):
        n = re.sub(r"\s", "", m.group(1))
        if n not in seen:
            seen.append(n)
    return sorted(seen, key=lambda n: not luhn_valid(n))
