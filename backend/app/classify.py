"""Work out what kind of document was uploaded, from its own wording.

Each type has weighted keywords (and a few structural signals, such as a valid
SA ID number or a run of bank transactions). The highest score wins when it is
clearly ahead. Otherwise the user is asked to choose, with the likeliest types
suggested first. Deterministic: the same text always gives the same answer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .bank_statement import parse_transactions
from .models import DocumentType
from .validators.sa_id import find_id_candidates, validate_sa_id

T = DocumentType

# (pattern, weight). Patterns run on upper-case text with collapsed spaces.
SIGNALS: dict[DocumentType, list[tuple[str, float]]] = {
    T.INVOICE: [
        (r"\bTAX INVOICE\b", 4), (r"\bINVOICE\s*(NO|NUMBER|#|DATE)\b", 4), (r"\bINVOICE\b", 2),
        (r"\bQUOTATION\b|\bQUOTE\s*(NO|NUMBER|#)\b", 4), (r"\bSUB[-\s]?TOTAL\b", 2), (r"\bBILL\s+TO\b", 2),
        (r"\bAMOUNT\s+DUE\b|\bBALANCE\s+DUE\b|\bTOTAL\s+DUE\b", 2), (r"\bVAT\b", 1), (r"\bDUE\s+DATE\b", 1),
        (r"\bQTY\b|\bQUANTITY\b|\bUNIT\s+PRICE\b", 2), (r"\bPURCHASE\s+ORDER\b|\bP\.?O\.?\s+NO\b", 1),
    ],
    T.SUPPLIER_LETTER: [
        (r"\bDEAR\b", 3), (r"\b(KIND\s+)?REGARDS\b|\bYOURS\s+(SINCERELY|FAITHFULLY)\b|\bSINCERELY\b", 3),
        (r"\bPLEASE\s+NOTE\b|\bKINDLY\b", 1), (r"\bNOTICE\s+OF\b|\bNOTIFICATION\b|\bNOTICE\b", 2),
        (r"\bCHANGE\s+OF\s+BANK(ING)?\s+DETAILS\b|\bBANK(ING)?\s+DETAILS\s+HAVE\s+CHANGED\b", 5),
        (r"\bVALUED\s+(CUSTOMER|CLIENT)\b|\bTO\s+WHOM\s+IT\s+MAY\s+CONCERN\b", 2),
        (r"\bRE\s*:", 1), (r"\bFINANCIAL\s+MANAGER\b|\bACCOUNTS\s+(TEAM|DEPARTMENT)\b", 1),
    ],
    T.CONTRACT: [
        (r"\bAGREEMENT\b", 3), (r"\bCONTRACT\b", 2), (r"\bSERVICE\s+LEVEL\b", 3), (r"\bBETWEEN\b", 1),
        (r"\bPART(Y|IES)\b", 2), (r"\bTERMINATION\b|\bTERMINATE\b", 2), (r"\bWHEREAS\b|\bHEREBY\b|\bHEREIN\b", 3),
        (r"\bCLAUSE\b", 2), (r"\bTERM\s*:|\b\d+\.\s+TERM\b", 1), (r"\bSIGNATURE\b|\bSIGNED\s+AT\b|\bWITNESS\b", 2),
        (r"\bGOVERNING\s+LAW\b|\bCONFIDENTIALITY\b|\bINDEMNIF", 2),
    ],
    T.SA_ID: [
        (r"\bREPUBLIC\s+OF\s+SOUTH\s+AFRICA\b|\bSUID[-\s]?AFRIKA\b", 3), (r"\bIDENTITY\s+(DOCUMENT|CARD|NUMBER)\b", 4),
        (r"\bNATIONAL\s+IDENTITY\b|\bSMART\s+ID\b", 4), (r"\bSURNAME\b|\bVAN\s*/\s*SURNAME\b", 2),
        (r"\bFORENAMES?\b|\bNAMES\b", 1), (r"\bCOUNTRY\s+OF\s+BIRTH\b", 3), (r"\bDATE\s+OF\s+BIRTH\b", 1),
        (r"\bNATIONALITY\b|\bCITIZENSHIP\b|\bSTATUS\s*:?\s*CITIZEN\b", 2), (r"\bHOME\s+AFFAIRS\b", 2),
    ],
    T.PAYSLIP: [
        (r"\bPAY\s*SLIP\b|\bPAYSLIP\b|\bSALARY\s+ADVICE\b|\bREMUNERATION\s+ADVICE\b", 5),
        (r"\bGROSS\s+(PAY|EARNINGS|SALARY|REMUNERATION)\b", 3), (r"\bNETT?\s+(PAY|SALARY)\b", 3),
        (r"\bPAYE\b", 2), (r"\bUIF\b", 2), (r"\bDEDUCTIONS\b", 2), (r"\bEARNINGS\b", 1),
        (r"\bEMPLOYEE\s*(NO|NUMBER|CODE|NAME)?\b", 1), (r"\bBASIC\s+(SALARY|PAY)\b", 2), (r"\bPAY\s+(DATE|PERIOD)\b", 2),
    ],
    T.BANK_STATEMENT: [
        (r"\bOPENING\s+BALANCE\b", 3), (r"\bCLOSING\s+BALANCE\b", 3), (r"\bSTATEMENT\s+PERIOD\b", 3),
        (r"\b(ACCOUNT|BANK)\s+STATEMENT\b", 3), (r"\bBRANCH\s+CODE\b", 1), (r"\bAVAILABLE\s+BALANCE\b", 2),
        (r"\bDEBIT\s+ORDER\b|\bPOS\s+PURCHASE\b|\bATM\b|\bEFT\b", 1),
    ],
    T.PROOF_OF_ADDRESS: [
        (r"\bMUNICIPAL(ITY)?\b|\bCITY\s+OF\b|\bMETRO(POLITAN)?\b|\bLOCAL\s+MUNICIPALITY\b", 4),
        (r"\bPROPERTY\s+RATES\b|\bRATES\s+AND\s+TAXES\b", 3), (r"\bWATER\s+(AND\s+SANITATION)?\b", 2),
        (r"\bELECTRICITY\b|\bREFUSE\b|\bSEWERAGE\b|\bKWH\b", 2), (r"\bESKOM\b|\bTELKOM\b|\bVODACOM\b|\bMTN\b", 2),
        (r"\bLEASE\s+AGREEMENT\b|\bPROOF\s+OF\s+(ADDRESS|RESIDENCE)\b", 3), (r"\bSTATEMENT\s+DATE\b", 1),
    ],
}

MIN_SCORE = 6.0  # below this the document isn't clearly any type
MIN_LEAD = 1.25  # the winner must beat the runner-up by this factor
ORDER = [T.INVOICE, T.SUPPLIER_LETTER, T.CONTRACT, T.SA_ID, T.PAYSLIP, T.BANK_STATEMENT,
         T.PROOF_OF_ADDRESS, T.OTHER]


@dataclass
class Detection:
    type: DocumentType | None  # None when the user must choose
    confidence: str  # "high" | "medium" | "none"
    suggestions: list[DocumentType] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    reason: str = ""


class NeedsDocumentType(Exception):
    def __init__(self, detection: Detection):
        super().__init__(detection.reason)
        self.detection = detection


def scores(text: str) -> dict[DocumentType, float]:
    flat = re.sub(r"\s+", " ", text.upper())
    out = {t: sum(w for p, w in sig if re.search(p, flat)) for t, sig in SIGNALS.items()}
    # Structural signals that keywords can't fake easily.
    valid_ids = [c for c in find_id_candidates(text) if validate_sa_id(c).is_valid]
    if valid_ids and out[T.SA_ID] >= 3:
        out[T.SA_ID] += 4
    txns = len(parse_transactions(text))
    if txns >= 3:
        out[T.BANK_STATEMENT] += min(8, txns)
    # A municipal account is also a "tax invoice"; utility wording decides it.
    if out[T.PROOF_OF_ADDRESS] >= 6:
        out[T.INVOICE] *= 0.5
    # A letter that is mostly an invoice (or contract) with a "Dear" line stays an invoice.
    if out[T.INVOICE] >= 10:
        out[T.SUPPLIER_LETTER] *= 0.5
    return out


def classify(text: str) -> Detection:
    if len(text.strip()) < 25:
        return Detection(type=None, confidence="none", suggestions=ORDER[:4],
                         reason="Too little text could be read to tell what kind of document this is.")
    s = scores(text)
    ranked = sorted(s.items(), key=lambda kv: (-kv[1], ORDER.index(kv[0])))
    (best, top), (_, second) = ranked[0], ranked[1]
    as_dict = {t.value: round(v, 1) for t, v in ranked}
    suggestions = [t for t, v in ranked if v > 0][:3]
    if top >= MIN_SCORE and top >= second * MIN_LEAD:
        confidence = "high" if top >= MIN_SCORE * 1.5 and top >= second * 2 else "medium"
        return Detection(type=best, confidence=confidence,
                         suggestions=[t for t in suggestions if t != best], scores=as_dict)
    reason = ("This document could be more than one type." if top >= MIN_SCORE else
              "We couldn't recognise what kind of document this is.")
    return Detection(type=None, confidence="none", suggestions=suggestions or ORDER[:3], scores=as_dict,
                     reason=reason)
