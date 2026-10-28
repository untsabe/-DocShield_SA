from fastapi.testclient import TestClient

from app import config, main
from app.main import app

from conftest import document_image, make_id

client = TestClient(app)


def post(data: bytes, doc="sa_id", consent="true", name="doc.jpg", mime="image/jpeg"):
    return client.post(
        "/api/analyze",
        files={"file": (name, data, mime)},
        data={"document_type": doc, "consent": consent},
    )


def setup_function():
    main._hits.clear()


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert set(r.json()["document_types"]) == {"invoice", "supplier_letter", "contract", "other", "sa_id",
                                              "payslip", "proof_of_address", "bank_statement"}
    assert r.headers["cache-control"] == "no-store"


def test_requires_consent(fake_ocr):
    r = post(document_image(), consent="false")
    assert r.status_code == 400 and "POPIA" in r.json()["detail"]


def test_rejects_non_image(fake_ocr):
    r = post(b"<script>alert(1)</script>" * 10, name="x.jpg")
    assert r.status_code == 415


def test_rejects_unknown_doc_type(fake_ocr):
    assert post(document_image(), doc="passport").status_code == 422


def test_rejects_oversized(fake_ocr, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1000)
    assert post(document_image()).status_code == 413


def test_rejects_empty(fake_ocr):
    assert post(b"").status_code == 400


def test_id_scan_green(fake_ocr):
    n = make_id()
    fake_ocr["text"] = (f"REPUBLIC OF SOUTH AFRICA\nNATIONAL IDENTITY CARD\nSurname MOKOENA\n"
                        f"Identity Number {n}\nDate of Birth 25 JUL 1991\nSex M\n")
    r = post(document_image(quality=92))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "GREEN", body["findings"]
    assert body["ela"]["image"].startswith("data:image/png;base64,")
    assert n not in r.text  # full ID number is never echoed back


def test_id_scan_red_on_bad_checksum(fake_ocr):
    n = make_id()
    bad = n[:-1] + str((int(n[-1]) + 1) % 10)
    fake_ocr["text"] = f"REPUBLIC OF SOUTH AFRICA Surname X\nIdentity Number {bad}\n"
    body = post(document_image(quality=92)).json()
    assert body["verdict"] == "RED"
    assert body["recommendation"]["title"] == "Do not rely on this document"


def test_payslip_does_not_require_id(fake_ocr):
    fake_ocr["text"] = ("PAYSLIP\nEmployee J Smith\nPay Date 25/10/2026\nEARNINGS\n"
                        "Gross Pay 10 000.00\nDEDUCTIONS\nUIF 100.00\n"
                        "Total Deductions 1 500.00\nNet Pay 8 500.00\n")
    body = post(document_image(quality=92), doc="payslip").json()
    ids = {f["id"] for f in body["findings"]}
    assert not any(i.startswith("id_") for i in ids)
    assert body["document_type"] == "payslip"


def test_ocr_unavailable_never_green(fake_ocr):
    fake_ocr["available"] = False
    body = post(document_image(quality=92), doc="proof_of_address").json()
    assert body["verdict"] == "AMBER"
    assert body["ocr"]["available"] is False


def test_png_accepted_with_ela_reference_only(fake_ocr):
    fake_ocr["text"] = "x"
    body = post(document_image("PNG"), name="d.png", mime="image/png").json()
    assert body["ela"]["level"] == "not_applicable"


def test_low_quality_image_flagged(fake_ocr):
    fake_ocr["text"] = ""
    body = post(document_image(size=(300, 200), quality=92)).json()
    ids = {f["id"] for f in body["findings"]}
    assert "q_resolution" in ids and "ocr_no_text" in ids
    assert body["recommendation"]["steps"][0].startswith("Request a sharper photo")


def test_rate_limit(fake_ocr, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MINUTE", 2)
    img = document_image(size=(400, 300))
    assert post(img).status_code == 200
    assert post(img).status_code == 200
    assert post(img).status_code == 429
