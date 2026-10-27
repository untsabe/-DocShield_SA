from datetime import date

from app import rules, scoring
from app.models import DocumentType

from conftest import make_id

TODAY = date(2026, 10, 27)


def by_id(findings):
    return {f.id: f for f in findings}


def id_text(number, dob="1991-07-25", sex="M"):
    return (f"REPUBLIC OF SOUTH AFRICA\nNATIONAL IDENTITY CARD\nSurname MOKOENA\n"
            f"Names THABO SIPHO\nSex {sex}\nNationality RSA South African\n"
            f"Identity Number {number}\nDate of Birth {dob}\nStatus Citizen\n")


# ------------------------------------------------------------ SA ID

def test_clean_id_is_green():
    f = rules.sa_id_rules(id_text(make_id()), 90, TODAY)
    ids = by_id(f)
    assert ids["id_format"].status == "pass"
    assert ids["id_checksum"].status == "pass"
    assert ids["id_dob"].status == "pass"
    assert ids["id_sex"].status == "pass"
    assert ids["id_status"].status == "pass"
    assert scoring.score(f)[0] == "GREEN"


def test_checksum_failure_is_red_when_confident():
    n = make_id()
    bad = n[:-1] + str((int(n[-1]) + 1) % 10)
    f = rules.sa_id_rules(id_text(bad), 90, TODAY)
    assert by_id(f)["id_checksum"].critical
    assert scoring.score(f)[0] == "RED"


def test_checksum_failure_with_poor_ocr_is_not_automatic_red():
    n = make_id()
    bad = n[:-1] + str((int(n[-1]) + 1) % 10)
    f = rules.sa_id_rules(id_text(bad), 40, TODAY)
    assert not by_id(f)["id_checksum"].critical
    assert scoring.score(f)[0] == "AMBER"


def test_dob_mismatch_is_flagged():
    f = rules.sa_id_rules(id_text(make_id(), dob="26 JUL 1991"), 90, TODAY)
    assert by_id(f)["id_dob"].status == "fail"
    assert scoring.score(f)[0] == "AMBER"


def test_sex_and_status_mismatch():
    f = rules.sa_id_rules(id_text(make_id(cit="1"), sex="F"), 90, TODAY)
    ids = by_id(f)
    assert ids["id_sex"].status == "fail"
    assert ids["id_status"].status == "warn"
    assert scoring.score(f)[0] == "AMBER"


def test_missing_id_number():
    f = rules.sa_id_rules("REPUBLIC OF SOUTH AFRICA Surname X", 90, TODAY)
    assert by_id(f)["id_number_found"].status == "warn"
    assert scoring.score(f)[0] == "AMBER"


def test_invalid_birth_date_is_red():
    f = rules.sa_id_rules(id_text(make_id("911340")), 90, TODAY)
    assert by_id(f)["id_format"].critical


# ------------------------------------------------------------ payslip

def payslip(gross="25 000.00", ded="5 250.00", net="19 750.00", uif="177.12",
            when="25/10/2026", extra=""):
    return (f"ACME TRADING (PTY) LTD\nPAYSLIP\nEmployee: J Smith\nPay Date {when}\n"
            f"Basic Salary 25 000.00\nEARNINGS\nGross Pay {gross}\nDEDUCTIONS\n"
            f"PAYE 5 072.88\nUIF {uif}\nTotal Deductions {ded}\nNet Pay {net}\n{extra}")


def test_consistent_payslip_is_green():
    f = rules.payslip_rules(payslip(), TODAY)
    ids = by_id(f)
    assert ids["ps_totals"].status == "pass"
    assert ids["ps_uif"].status == "pass"
    assert ids["ps_date"].status == "pass"
    assert "doc_id_number" not in ids  # no ID printed, so no ID check is forced
    assert scoring.score(f)[0] == "GREEN"


def test_payslip_totals_mismatch():
    f = rules.payslip_rules(payslip(net="21 750.00"), TODAY)
    assert by_id(f)["ps_totals"].status == "fail"
    assert scoring.score(f)[0] == "AMBER"


def test_payslip_net_greater_than_gross():
    f = rules.payslip_rules(payslip(gross="15 000.00", net="19 750.00"), TODAY)
    assert by_id(f)["ps_net_gt_gross"].status == "fail"


def test_payslip_future_and_old_dates():
    assert by_id(rules.payslip_rules(payslip(when="25/12/2026"), TODAY))["ps_date"].status == "fail"
    assert by_id(rules.payslip_rules(payslip(when="25/01/2026"), TODAY))["ps_date"].status == "warn"


def test_payslip_uif_unusual():
    f = rules.payslip_rules(payslip(uif="400.00"), TODAY)
    assert by_id(f)["ps_uif"].status == "warn"


def test_payslip_optional_id_check():
    f = rules.payslip_rules(payslip(extra=f"ID Number {make_id()}"), TODAY)
    assert by_id(f)["doc_id_number"].status == "pass"
    n = make_id()
    bad = n[:-1] + str((int(n[-1]) + 1) % 10)
    f = rules.payslip_rules(payslip(extra=f"ID Number {bad}"), TODAY)
    assert by_id(f)["doc_id_number"].status == "warn"
    assert not by_id(f)["doc_id_number"].critical


# ------------------------------------------------------------ proof of address

def poa(when="Statement Date 01/10/2026"):
    return ("CITY OF CAPE TOWN\nMUNICIPAL ACCOUNT\nMr T Mokoena\n12 Long Street\n"
            f"Cape Town\nWestern Cape\n8001\n{when}\nDue Date 15/11/2026\nAmount due R 1 250.00")


def test_recent_poa_is_green():
    f = rules.proof_of_address_rules(poa(), TODAY)
    ids = by_id(f)
    assert ids["poa_issuer"].status == "pass"
    assert ids["poa_address"].status == "pass"
    assert ids["poa_date"].status == "pass"
    assert scoring.score(f)[0] == "GREEN"


def test_old_poa_is_flagged():
    f = rules.proof_of_address_rules(poa("Statement Date 01/03/2026"), TODAY)
    assert by_id(f)["poa_date"].status == "warn"


def test_future_poa_is_flagged():
    f = rules.proof_of_address_rules(poa("Statement Date 01/12/2026"), TODAY)
    assert by_id(f)["poa_date"].status == "fail"


def test_poa_due_date_not_mistaken_for_statement_date():
    f = rules.proof_of_address_rules(poa("Printed 05/10/2026"), TODAY)
    assert by_id(f)["poa_date"].status == "pass"
    assert "2026-10-05" in by_id(f)["poa_date"].detail


def test_poa_without_address():
    f = rules.proof_of_address_rules("Some text without anything useful 01/10/2026", TODAY)
    assert by_id(f)["poa_address"].status == "warn"
    assert scoring.score(f)[0] == "AMBER"


# ------------------------------------------------------------ recommendations

def test_recommendations_are_document_specific_and_neutral():
    for doc in DocumentType:
        for verdict in ("GREEN", "AMBER", "RED"):
            rec = scoring.recommendation(doc, verdict, [])
            text = (rec.title + rec.text + " ".join(rec.steps)).lower()
            assert "landlord" not in text and "tenant" not in text.replace("lessee", "")
    assert "payslip" in scoring.recommendation(DocumentType.PAYSLIP, "AMBER", []).title.lower()


# ------------------------------------------------------------ scoring / OCR layout

def test_quality_issues_alone_never_red():
    from app.models import Finding
    poor = [Finding(id=f"q{i}", title="q", detail="", status="warn", category="quality", points=25)
            for i in range(4)]
    verdict, risk = scoring.score(poor)
    assert verdict == "AMBER" and risk == scoring.QUALITY_POINTS_CAP


def test_visual_rows_pair_labels_with_values():
    from app.ocr import _visual_rows
    # Tesseract output where labels and values come back as separate columns.
    words = [("Sex", 100, 60), ("Status", 200, 60), ("F", 102, 500), ("Citizen", 198, 500)]
    data = {"text": [w for w, _, _ in words], "top": [t for _, t, _ in words],
            "left": [x for _, _, x in words], "height": [30] * 4, "conf": [95] * 4}
    assert _visual_rows(data).splitlines() == ["Sex F", "Status Citizen"]
    f = rules.sa_id_rules("REPUBLIC OF SOUTH AFRICA\nSurname X\n" + _visual_rows(data)
                          + f"\nIdentity Number {make_id(cit='1')}", 90, TODAY)
    assert by_id(f)["id_sex"].status == "fail" and by_id(f)["id_status"].status == "warn"
