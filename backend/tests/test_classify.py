"""Automatic document-type detection and the 'please choose' fallback."""
import pytest
from fastapi.testclient import TestClient

from app.classify import classify
from app.main import app
from app.models import DocumentType as T
from tests.conftest import make_id
from tools.doc_builders import TYPICAL_MONTH, bank_statement_lines, pdf_document

client = TestClient(app)


@pytest.mark.parametrize("text, expected", [
    ("TAX INVOICE\nInvoice No: INV-1\nBill To: Example CC\nQty Description Unit Price\nSubtotal R 100.00\n"
     "VAT R 15.00\nTotal Due R 115.00", T.INVOICE),
    ("QUOTATION\nQuote No: Q-7\nQty Description Unit Price\nSubtotal R 100.00\nVAT R 15.00", T.INVOICE),
    ("Dear Valued Customer\nCHANGE OF BANKING DETAILS\nPlease note that our banking details have changed.\n"
     "Kind regards\nAccounts team", T.SUPPLIER_LETTER),
    ("SERVICE LEVEL AGREEMENT\nThis agreement is entered into between the parties.\n1. Term: 12 months\n"
     "2. Termination: either party may terminate.\nSignature", T.CONTRACT),
    (f"REPUBLIC OF SOUTH AFRICA\nNATIONAL IDENTITY CARD\nSurname TESTPERSON\nNames THABO\n"
     f"Date of Birth 25 JUL 1991\nCountry of Birth RSA\nIdentity Number {make_id()}", T.SA_ID),
    ("SAMPLE TRADING PAYSLIP\nEmployee No 42\nBasic Salary R 25 000.00\nGross Pay R 25 000.00\nPAYE R 4 000.00\n"
     "UIF R 177.12\nTotal Deductions R 4 177.12\nNet Pay R 20 822.88\nPay Date 25/10/2026", T.PAYSLIP),
    ("CITY OF TSHWANE\nMUNICIPAL ACCOUNT\nTAX INVOICE / STATEMENT\nProperty Rates R 845.20\n"
     "Water and Sanitation R 412.75\nElectricity 350 kWh R 1 120.40\nStatement Date 01/10/2026", T.PROOF_OF_ADDRESS),
])
def test_recognises_each_type(text, expected):
    d = classify(text)
    assert d.type == expected, d.scores


def test_bank_statement_recognised_from_transactions():
    from datetime import date
    rows = bank_statement_lines("Capitec Bank", "470010", date(2026, 9, 1), date(2026, 9, 30), TYPICAL_MONTH, 1334.75)
    text = "\n".join(f"{l} {r}" for l, r, *_ in rows)
    assert classify(text).type == T.BANK_STATEMENT


@pytest.mark.parametrize("text", [
    "", "Hello", "Meeting notes: discuss the new office layout and the team lunch on Friday afternoon.",
])
def test_unrecognised_text_asks_the_user(text):
    d = classify(text)
    assert d.type is None and d.suggestions


def test_api_auto_detects_and_reports_it():
    pdf = pdf_document([("TAX INVOICE", "", 14, True), ("Invoice No: INV-1", "", 10, False),
                        ("Bill To: Example CC", "", 10, False), ("Subtotal", "R 100.00", 10, False),
                        ("VAT (15%)", "R 15.00", 10, False), ("Total Due", "R 115.00", 10, True)])
    r = client.post("/api/analyze", files={"file": ("x.pdf", pdf, "application/pdf")},
                    data={"consent": "true"})  # no document_type at all
    assert r.status_code == 200
    body = r.json()
    assert body["document_type"] == "invoice"
    assert body["detection"]["auto"] is True


def test_api_asks_when_unsure_then_accepts_the_choice():
    pdf = pdf_document([("Minutes of the staff meeting", "", 12, True),
                        ("We discussed the new office layout and the year-end function.", "", 10, False)])
    r = client.post("/api/analyze", files={"file": ("x.pdf", pdf, "application/pdf")},
                    data={"document_type": "auto", "consent": "true"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["code"] == "needs_document_type" and detail["message"] and detail["suggestions"]
    r = client.post("/api/analyze", files={"file": ("x.pdf", pdf, "application/pdf")},
                    data={"document_type": "other", "consent": "true"})
    assert r.status_code == 200
    assert r.json()["detection"] == {"auto": False, "confidence": "user", "suggestions": []}


def test_api_rejects_unknown_type():
    r = client.post("/api/analyze", files={"file": ("x.pdf", b"%PDF-1.7", "application/pdf")},
                    data={"document_type": "passport", "consent": "true"})
    assert r.status_code == 422
