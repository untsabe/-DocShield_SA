"""Home Affairs identity check (demo mode): privacy, consent, expiry and outcomes."""
from fastapi.testclient import TestClient

from app import identity_check, main
from app.main import app

from conftest import document_image
from test_rules import id_text

client = TestClient(app)
ALIVE = identity_check._test_id("910725", "5800")
DECEASED = identity_check._test_id("540312", "5123")
NOT_FOUND = identity_check._test_id("880101", "4567")
REAL_LOOKING = identity_check._test_id("930214", "6012")  # valid but not in the demo register


def setup_function():
    main._hits.clear()


def scan(fake_ocr, number, surname="TESTPERSON"):
    fake_ocr["text"] = id_text(number).replace("MOKOENA", surname)
    return client.post("/api/analyze", files={"file": ("id.jpg", document_image(quality=92), "image/jpeg")},
                       data={"document_type": "sa_id", "consent": "true"}).json()


def verify(ref, consent=True):
    return client.post("/api/verify-identity", json={"ref": ref, "consent": consent})


def test_offer_never_contains_full_id_number(fake_ocr):
    body = scan(fake_ocr, ALIVE)
    offer = body["identity_check"]
    assert offer["available"] and offer["demo"] and offer["masked_id"].startswith("910725 ")
    import json
    assert ALIVE not in json.dumps(body)  # not in the offer, nor anywhere else in the response


def test_alive_person(fake_ocr):
    body = scan(fake_ocr, ALIVE)
    r = verify(body["identity_check"]["ref"]).json()
    assert r["status"] == "alive" and r["severity"] == "pass" and r["names_match"] is True and r["demo"]


def test_alive_but_surname_differs(fake_ocr):
    body = scan(fake_ocr, ALIVE, surname="SOMEONEELSE")
    r = verify(body["identity_check"]["ref"]).json()
    assert r["status"] == "alive" and r["severity"] == "warn" and r["names_match"] is False


def test_deceased_person(fake_ocr):
    body = scan(fake_ocr, DECEASED, surname="SAMPLE")
    r = verify(body["identity_check"]["ref"]).json()
    assert r["status"] == "deceased" and r["severity"] == "fail" and r["date_of_death"] == "2025-08-14"


def test_not_on_register(fake_ocr):
    r = verify(scan(fake_ocr, NOT_FOUND)["identity_check"]["ref"]).json()
    assert r["status"] == "not_found" and r["severity"] == "fail"


def test_demo_never_invents_results_for_other_ids(fake_ocr):
    r = verify(scan(fake_ocr, REAL_LOOKING)["identity_check"]["ref"]).json()
    assert r["status"] == "unknown" and r["severity"] == "info"


def test_requires_consent(fake_ocr):
    ref = scan(fake_ocr, ALIVE)["identity_check"]["ref"]
    assert verify(ref, consent=False).status_code == 400


def test_cannot_look_up_arbitrary_numbers():
    import base64, json
    forged = base64.urlsafe_b64encode(json.dumps({"id": DECEASED}).encode()).decode()
    assert verify(forged + "x" * 20).status_code == 400


def test_reference_expires(fake_ocr, monkeypatch):
    ref = scan(fake_ocr, ALIVE)["identity_check"]["ref"]
    monkeypatch.setattr(identity_check, "REF_TTL_SECONDS", -1)
    r = verify(ref)
    assert r.status_code == 400 and "expired" in r.json()["detail"]


def test_no_offer_without_valid_id(fake_ocr):
    bad = ALIVE[:-1] + str((int(ALIVE[-1]) + 1) % 10)
    assert scan(fake_ocr, bad)["identity_check"]["available"] is False


def test_no_offer_for_other_document_types(fake_ocr):
    fake_ocr["text"] = "PAYSLIP Net Pay 1 000.00"
    body = client.post("/api/analyze", files={"file": ("p.jpg", document_image(quality=92), "image/jpeg")},
                       data={"document_type": "payslip", "consent": "true"}).json()
    assert body["identity_check"] is None
