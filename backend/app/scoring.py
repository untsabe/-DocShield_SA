"""Deterministic Green/Amber/Red scoring and plain-language recommendations."""
from __future__ import annotations

from .models import DocumentType, Finding, Recommendation

AMBER_THRESHOLD = 20
RED_THRESHOLD = 60

DISCLAIMER = (
    "DocShield SA screens the image you supplied for potential issues. It does not "
    "authenticate identities or confirm whether a document is genuine or forged. "
    "Always verify important documents through the issuing organisation or an "
    "authorised verification service."
)


QUALITY_POINTS_CAP = 40  # poor photos alone justify Amber ("get a better copy"), never Red


def score(findings: list[Finding]) -> tuple[str, int]:
    quality = min(QUALITY_POINTS_CAP, sum(f.points for f in findings if f.category == "quality"))
    other = sum(f.points for f in findings if f.category != "quality")
    total = min(100, quality + other)
    if any(f.critical for f in findings):
        return "RED", max(total, 80)
    if total >= RED_THRESHOLD:
        return "RED", total
    if total >= AMBER_THRESHOLD:
        return "AMBER", total
    return "GREEN", total


HEADLINES = {"GREEN": "Low risk", "AMBER": "Needs review", "RED": "High risk"}


def summary(verdict: str, findings: list[Finding]) -> str:
    risky = [f for f in findings if f.points > 0]
    quality_only = risky and all(f.category == "quality" for f in risky)
    if verdict == "GREEN":
        return ("No significant issues were found in the checks that could be run. "
                "Continue with your normal verification process.")
    if verdict == "AMBER":
        if quality_only:
            return ("Image quality limited the checks. Request a clearer photo or review "
                    "the original document.")
        return ("Some inconsistencies or possible signs of editing were found. Review the "
                "original document before relying on it.")
    return ("Serious inconsistencies or validation failures were found. Do not rely on this "
            "document without independent verification.")


_RECS = {
    DocumentType.SA_ID: {
        "GREEN": ("Proceed with your normal checks",
                  "The ID number is structurally valid and no strong signs of editing were "
                  "found. This screening does not prove the document is genuine.",
                  ["Compare the photo and details with the person presenting the document.",
                   "For significant decisions, confirm identity through an authorised "
                   "verification service linked to the Department of Home Affairs."]),
        "AMBER": ("Review the original document",
                  "Some details could not be confirmed. Inspect the original ID before "
                  "relying on it.",
                  ["Ask to see the original ID document in person.",
                   "Confirm identity through an authorised verification service linked to "
                   "the Department of Home Affairs."]),
        "RED": ("Do not rely on this document",
                "Key identity checks failed. Verify identity independently before making "
                "any decision.",
                ["Inspect the original ID document in person.",
                 "Verify the ID number through an authorised verification service.",
                 "If you suspect fraud, report it to SAPS or the Southern African Fraud "
                 "Prevention Service (SAFPS)."]),
    },
    DocumentType.PAYSLIP: {
        "GREEN": ("Proceed with your normal checks",
                  "The payslip's figures and dates appear consistent. This screening does "
                  "not confirm employment or income.",
                  ["Confirm employment with the employer using contact details you find "
                   "independently, not those printed on the payslip.",
                   "Where income matters, compare against bank statements showing salary "
                   "deposits."]),
        "AMBER": ("Review the original payslip",
                  "Some figures or details could not be confirmed. Check the original "
                  "before relying on it.",
                  ["Request the original payslip, or a copy sent directly by the employer's "
                   "payroll department.",
                   "Cross-check net pay against salary deposits on a bank statement."]),
        "RED": ("Do not rely on this payslip",
                "The payslip contains inconsistencies that genuine payroll systems would not "
                "normally produce.",
                ["Verify employment and income directly with the employer using independently "
                 "sourced contact details.",
                 "Request recent bank statements showing salary deposits.",
                 "If you suspect fraud, report it to SAPS or SAFPS."]),
    },
    DocumentType.PROOF_OF_ADDRESS: {
        "GREEN": ("Proceed with your normal checks",
                  "The document appears recent and contains a readable address. This "
                  "screening does not confirm that the person lives there.",
                  ["Check that the name and address match the other details you were given.",
                   "Where required, confirm the account with the issuing organisation."]),
        "AMBER": ("Review the original document",
                  "Some details could not be confirmed, or the document may be out of date.",
                  ["Request a statement issued within the last three months, or the "
                   "original document.",
                   "Confirm the account holder and address with the issuing organisation."]),
        "RED": ("Do not rely on this document",
                "The document contains inconsistencies that suggest it may have been altered.",
                ["Request alternative proof of address obtained directly from the issuer, "
                 "such as a municipal account or a bank-stamped letter.",
                 "If you suspect fraud, report it to SAPS or SAFPS."]),
    },
}


def recommendation(doc_type: DocumentType, verdict: str, findings: list[Finding]) -> Recommendation:
    title, text, steps = _RECS[doc_type][verdict]
    steps = list(steps)
    if any(f.category == "quality" and f.points > 0 for f in findings):
        steps.insert(0, "Request a sharper photo in good light, with all four corners visible "
                        "and no glare.")
    return Recommendation(title=title, text=text, steps=steps)
