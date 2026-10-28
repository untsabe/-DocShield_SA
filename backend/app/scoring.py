"""Deterministic Green/Amber/Red scoring and plain-language recommendations."""
from __future__ import annotations

from .models import DocumentType, Finding, Recommendation

AMBER_THRESHOLD = 20
RED_THRESHOLD = 60

DISCLAIMER = (
    "DocShield SA screens the document you supplied for risk signals such as phishing links, hidden "
    "instructions and payment-fraud red flags. It cannot prove that a document is safe or genuine. "
    "Always confirm payment details and important documents directly with the sender, using contact "
    "details you already trust."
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
        return ("Some warning signs were found. Check with the sender before you click, pay or "
                "rely on this document.")
    return ("Serious warning signs were found. Do not click links, open attachments or make any "
            "payment until you have verified this document independently.")


_PAY_SAFELY = "Phone the supplier on a number you already have (from an earlier invoice, their website or your records), never one printed in this document."
_BUSINESS = {
    "GREEN": ("Proceed with your normal checks",
              "No phishing links, hidden instructions or payment red flags were found. This does not prove "
              "the document is genuine.",
              ["If this is the first payment to this supplier, or the bank details differ from last time, "
               "confirm them by phone before paying.",
               "Hover over links before clicking, and type familiar website addresses yourself."]),
    "AMBER": ("Check with the sender before you act",
              "Some warning signs were found. Don't click links or pay until you've confirmed the details.",
              [_PAY_SAFELY,
               "Don't use links, phone numbers or bank details from this document to do the checking.",
               "Ask a colleague for a second opinion before releasing any payment."]),
    "RED": ("Do not click, open or pay",
            "This document shows strong signs of fraud or phishing.",
            ["Don't click any links, enable macros or open attachments in it.",
             _PAY_SAFELY,
             "If you already paid, phone your bank's fraud line immediately; quick action can stop the "
             "transfer.",
             "Report it to SABRIC or SAPS, and warn colleagues who may have received the same document."]),
}

_RECS = {
    DocumentType.INVOICE: _BUSINESS,
    DocumentType.SUPPLIER_LETTER: _BUSINESS,
    DocumentType.CONTRACT: {
        **_BUSINESS,
        "GREEN": ("Proceed with your normal checks",
                  "No phishing links, hidden instructions or active content were found. This screening does "
                  "not review the contract's terms.",
                  ["Read the terms yourself, or ask your attorney for important agreements.",
                   "Sign through a platform you trust, not through links inside the document."]),
    },
    DocumentType.OTHER: _BUSINESS,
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
    DocumentType.BANK_STATEMENT: {
        "GREEN": ("Proceed with your normal checks",
                  "The statement's balances add up and nothing significant was found. This screening "
                  "does not confirm the account or its owner.",
                  ["Check that the account holder's name matches the applicant's ID.",
                   "Compare salary deposits with the payslip's net pay.",
                   "For significant decisions, ask for a stamped statement or confirmation directly "
                   "from the bank."]),
        "AMBER": ("Review the original statement",
                  "Some details could not be confirmed or need a closer look.",
                  ["Ask for the statement to be downloaded from online banking in front of you, or "
                   "emailed directly by the bank.",
                   "Compare salary deposits with the payslip's net pay."]),
        "RED": ("Do not rely on this statement",
                "The statement's figures are inconsistent in ways a bank's system would not produce, "
                "which usually means it was edited.",
                ["Request a statement sent directly by the bank, or a bank-stamped copy.",
                 "Verify income with the employer using independently sourced contact details.",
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
