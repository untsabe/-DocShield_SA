"""Bank statement rules: running balance, branch codes, dates, and full uploads."""
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app import main, scoring
from app.bank_statement import bank_statement_rules, detect_bank, parse_transactions
from app.main import app
from tools.doc_builders import TYPICAL_MONTH, bank_statement_lines, docx_document, pdf_document

client = TestClient(app)
TODAY = date(2026, 10, 27)
START, END = date(2026, 9, 1), date(2026, 9, 30)


def setup_function():
    main._hits.clear()


def text_of(rows):
    return "\n".join(f"{l} {r}".strip() for l, r, _, _ in rows)


def rules(rows, exact=True, conf=None, today=TODAY):
    return {f.id: f for f in bank_statement_rules(text_of(rows), today, exact, conf)}


def statement(**kw):
    args = dict(bank="Capitec Bank", branch_code="470010", period_start=START, period_end=END,
                transactions=TYPICAL_MONTH, opening=1334.75)
    args.update(kw)
    return bank_statement_lines(**args)


# ------------------------------------------------------------ rules

def test_genuine_statement_passes_everything():
    f = rules(statement())
    assert {k: v.status for k, v in f.items()} == {
        "bs_structure": "pass", "bs_branch": "pass", "bs_balance": "pass",
        "bs_closing": "pass", "bs_date": "pass"}
    assert scoring.score(list(f.values()))[0] == "GREEN"


def test_inflated_salary_breaks_running_balance_and_is_red():
    f = rules(statement(edit_amount=(0, 28810.55)))
    assert f["bs_balance"].status == "fail" and f["bs_balance"].critical
    assert "1 of 10" in f["bs_balance"].detail
    assert scoring.score(list(f.values()))[0] == "RED"


def test_balance_error_from_unclear_photo_is_not_automatic_red():
    f = rules(statement(edit_amount=(3, -65.00)), exact=False, conf=60)
    assert f["bs_balance"].status == "fail" and not f["bs_balance"].critical


def test_edited_closing_balance():
    f = rules(statement(closing_override=25000.00))
    assert f["bs_closing"].status == "fail"


def test_branch_code_of_another_bank():
    f = rules(statement(branch_code="250655"))  # FNB's code on a Capitec statement
    assert f["bs_branch"].status == "fail" and "Fnb" in f["bs_branch"].detail


def test_unknown_branch_code_is_only_info():
    assert rules(statement(branch_code="123456"))["bs_branch"].status == "info"


def test_out_of_order_dates():
    shuffled = [(10, "LATE ITEM", -100.0)] + TYPICAL_MONTH[1:3]
    f = rules(statement(transactions=shuffled))
    assert f["bs_dates"].status == "warn"


def test_old_and_future_statements():
    old = rules(statement(period_start=date(2026, 3, 1), period_end=date(2026, 3, 31)))
    assert old["bs_date"].status == "warn"
    future = rules(statement(period_start=TODAY + timedelta(days=20), period_end=TODAY + timedelta(days=50)))
    assert future["bs_date"].status == "fail"


def test_cr_dr_suffixes_and_dates_without_year():
    text = """FNB
ACCOUNT STATEMENT Branch Code 250655
Statement Date 30 Sep 2026
Opening Balance 500.00 Cr
01 Sep SALARY 10 000.00 Cr 10 500.00 Cr
02 Sep RENT 11 000.00 Dr 500.00 Dr
05 Sep REFUND 700.00 Cr 200.00 Cr
Closing Balance 200.00 Cr"""
    txns = parse_transactions(text)
    assert [t.balance for t in txns] == [10500.0, -500.0, 200.0]
    f = {x.id: x for x in bank_statement_rules(text, TODAY, True, None)}
    assert f["bs_balance"].status == "pass" and f["bs_closing"].status == "pass"
    assert f["bs_branch"].status == "pass"


def test_bank_detection_aliases():
    assert detect_bank("FIRST NATIONAL BANK statement") == "FNB"
    assert detect_bank("Standard Bank of South Africa") == "STANDARD BANK"
    assert detect_bank("Some Shop") is None


def test_unreadable_transactions():
    f = {x.id: x for x in bank_statement_rules("CAPITEC STATEMENT nothing else", TODAY, True, None)}
    assert f["bs_balance"].status == "warn"


# ------------------------------------------------------------ full uploads

def post(data: bytes, name: str):
    return client.post("/api/analyze", files={"file": (name, data, "application/octet-stream")},
                       data={"document_type": "bank_statement", "consent": "true"}).json()


def recent_statement(**kw):
    end = date.today().replace(day=1) - timedelta(days=1)
    return statement(period_start=end.replace(day=1), period_end=end, **kw)


def test_pdf_statement_green():
    body = post(pdf_document(recent_statement(), producer="Capitec Statements"), "s.pdf")
    assert body["document_label"] == "Bank statement"
    assert body["verdict"] == "GREEN", [f["title"] for f in body["findings"] if f["status"] != "pass"]


def test_pdf_statement_tampered_red():
    body = post(pdf_document(recent_statement(edit_amount=(0, 28810.55)), producer="Capitec Statements"), "s.pdf")
    assert body["verdict"] == "RED"
    assert body["recommendation"]["title"] == "Do not rely on this statement"


def test_word_statement_checked_too():
    body = post(docx_document(recent_statement()), "s.docx")
    ids = {f["id"]: f["status"] for f in body["findings"]}
    assert ids["bs_balance"] == "pass" and ids["doc_editable"] == "warn"


def test_repeated_ocr_passes_do_not_break_the_balance():
    rows = statement()
    doubled = text_of(rows) + "\n" + text_of(rows)  # OCR returns several copies of the page
    f = {x.id: x for x in bank_statement_rules(doubled, TODAY, False, 90)}
    assert f["bs_balance"].status == "pass" and "bs_dates" not in f
