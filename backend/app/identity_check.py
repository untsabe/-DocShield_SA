"""Optional Home Affairs identity check (alive / deceased / not on the register).

The document itself can't show whether an ID number belongs to a living person;
only the National Population Register can. In production this goes through an
authorised, paid provider (credit bureaus and KYC companies offer it). Until one
is configured, DocShield runs in DEMO mode, which only knows a few fictional
test ID numbers and says so for everything else. It never invents a result for a
real person.

Privacy and abuse protection:
- The browser never receives the full ID number. A scan returns an encrypted
  reference that expires after REF_TTL_SECONDS.
- A check needs explicit consent each time and is rate-limited like scans.
- Only references produced by scanning an ID can be checked, so the endpoint
  can't be used to look up arbitrary people.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from cryptography.fernet import Fernet, InvalidToken

from . import keys
from .models import IdentityCheckOffer, IdentityCheckResult
from .validators.sa_id import find_id_candidates, luhn_valid, validate_sa_id

REF_TTL_SECONDS = 30 * 60
PROVIDER = os.getenv("DOCSHIELD_IDENTITY_PROVIDER", "demo").lower()  # "demo" | "live" | "off"


# Encrypts (AES-128-CBC + HMAC-SHA256) the ID number held in the browser's reference.
_FERNET = Fernet(keys.fernet_key("identity-ref-fernet"))


def _fernet() -> Fernet:
    return _FERNET


class InvalidReference(ValueError):
    pass


# ------------------------------------------------------------------ offer (during a scan)


def surname_from_text(text: str) -> str | None:
    m = re.search(r"\bSURNAME\b\W{0,5}([A-Z][A-Z'\- ]{1,40})", text.upper())
    if not m:
        return None
    return m.group(1).strip().split("\n")[0].split("  ")[0].strip() or None


def offer(text: str) -> IdentityCheckOffer:
    """Called after an ID scan: offer a Home Affairs check if the number is valid."""
    if PROVIDER == "off":
        return IdentityCheckOffer(available=False, provider="off", demo=False,
                                  reason="Home Affairs checks are switched off on this server.")
    candidates = find_id_candidates(text)
    v = validate_sa_id(candidates[0]) if candidates else None
    if not v or not v.is_valid:
        return IdentityCheckOffer(available=False, provider=PROVIDER, demo=PROVIDER == "demo",
                                  reason="A valid ID number is needed before Home Affairs can be checked.")
    payload = json.dumps({"id": v.id_number, "surname": surname_from_text(text)}).encode()
    return IdentityCheckOffer(available=True, provider=PROVIDER, demo=PROVIDER == "demo",
                              masked_id=v.masked, ref=_fernet().encrypt(payload).decode())


# ------------------------------------------------------------------ providers


@dataclass
class Lookup:
    status: str  # "alive" | "deceased" | "not_found" | "unknown"
    surname: str | None = None
    date_of_death: date | None = None


def _test_id(yymmdd: str, seq: str, cit: str = "0") -> str:
    first12 = yymmdd + seq + cit + "8"
    return next(first12 + z for z in "0123456789" if luhn_valid(first12 + z))


# Fictional people used by the demo documents. Nothing here is real data.
DEMO_REGISTER: dict[str, Lookup] = {
    _test_id("910725", "5800"): Lookup("alive", "TESTPERSON"),
    _test_id("880314", "0231"): Lookup("alive", "EXAMPLE"),
    _test_id("540312", "5123"): Lookup("deceased", "SAMPLE", date(2025, 8, 14)),
    # Deliberately absent from the register: 880101 4567 08 x -> "not_found"
    _test_id("880101", "4567"): Lookup("not_found"),
}


class DemoProvider:
    name = "Demo register (fictional test data)"

    def lookup(self, id_number: str) -> Lookup:
        return DEMO_REGISTER.get(id_number, Lookup("unknown"))


class LiveProvider:
    """Plug a real, authorised provider in here.

    Implement lookup() with the provider's API (e.g. a credit bureau or KYC
    company that queries Home Affairs). Map its response to Lookup.
    """
    name = "Live provider"

    def lookup(self, id_number: str) -> Lookup:  # pragma: no cover - needs a contract
        raise NotImplementedError("No live identity provider is configured.")


def provider():
    return DemoProvider() if PROVIDER == "demo" else LiveProvider()


# ------------------------------------------------------------------ check


def _names_match(document: str | None, register: str | None) -> bool | None:
    if not document or not register:
        return None
    norm = lambda s: re.sub(r"[^A-Z]", "", s.upper())  # noqa: E731
    return norm(document) == norm(register)


def check(ref: str) -> IdentityCheckResult:
    try:
        data = json.loads(_fernet().decrypt(ref.encode(), ttl=REF_TTL_SECONDS))
    except (InvalidToken, ValueError) as e:
        raise InvalidReference("This check has expired. Please scan the ID again.") from e
    p = provider()
    found = p.lookup(data["id"])
    demo = isinstance(p, DemoProvider)
    masked = validate_sa_id(data["id"]).masked
    names = _names_match(data.get("surname"), found.surname)

    if found.status == "alive":
        title = "On the population register and alive"
        detail = f"{masked} is registered and not recorded as deceased."
        if names is False:
            title = "On the register, but the surname differs"
            detail += " The surname on the register does not match the surname on the document."
        severity = "warn" if names is False else "pass"
    elif found.status == "deceased":
        title = "Recorded as deceased"
        detail = (f"{masked} belongs to a person recorded as deceased"
                  + (f" on {found.date_of_death.isoformat()}" if found.date_of_death else "")
                  + ". Do not accept this document as proof of identity.")
        severity = "fail"
    elif found.status == "not_found":
        title = "Not found on the population register"
        detail = f"{masked} is a valid-looking number but no person is registered under it."
        severity = "fail"
    else:
        title = "Not in the demo register"
        detail = ("Demo mode only knows the fictional test IDs in the test-documents folder. "
                  "Connect an authorised provider to check real ID numbers.")
        severity = "info"

    return IdentityCheckResult(
        status=found.status, severity=severity, title=title, detail=detail,
        date_of_death=found.date_of_death.isoformat() if found.date_of_death else None,
        names_match=names, provider=p.name, demo=demo,
        checked_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
