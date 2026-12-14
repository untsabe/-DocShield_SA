"""Transport and OWASP protections at the HTTP layer."""
import pytest
from fastapi.testclient import TestClient
from starlette.formparsers import MultiPartParser

from app import config, documents, explainer, identity_check, keys, main
from app.main import app

client = TestClient(app)
https_client = TestClient(app, base_url="https://testserver")


def setup_function():
    main._hits.clear()


def test_security_headers_on_every_response():
    r = client.get("/api/health")
    h = r.headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["referrer-policy"] == "no-referrer"
    assert h["cache-control"] == "no-store"
    assert h["cross-origin-opener-policy"] == "same-origin"
    assert "server" not in h


def test_hsts_only_in_production(monkeypatch):
    # In development HSTS on localhost would lock every local project to HTTPS.
    assert https_client.get("/api/health").headers["strict-transport-security"] == "max-age=0"
    monkeypatch.setattr(config, "PRODUCTION", True)
    h = https_client.get("/api/health").headers["strict-transport-security"]
    assert "max-age=63072000" in h and "includeSubDomains" in h


def test_plain_http_refused_when_https_required(monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_HTTPS", True)
    assert client.get("/api/health").status_code == 403
    assert https_client.get("/api/health").status_code == 200


def test_cross_origin_post_blocked():
    r = client.post("/api/verify-identity", json={"ref": "x" * 30, "consent": True},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_cross_site_fetch_metadata_blocked():
    r = client.post("/api/verify-identity", json={"ref": "x" * 30, "consent": True},
                    headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


def test_null_origin_from_own_page_passes():
    # What Chrome/Safari send for the site's own POST under a no-referrer policy.
    r = client.post("/api/verify-identity", json={"ref": "x" * 30, "consent": True},
                    headers={"Origin": "null", "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 400  # reached the endpoint


@pytest.mark.parametrize("site", [None, "cross-site", "same-site", "none"])
def test_null_origin_otherwise_blocked(site):
    headers = {"Origin": "null"} | ({"Sec-Fetch-Site": site} if site else {})
    r = client.post("/api/verify-identity", json={"ref": "x" * 30, "consent": True}, headers=headers)
    assert r.status_code == 403


def test_allowed_origin_passes():
    r = client.post("/api/verify-identity", json={"ref": "x" * 30, "consent": True},
                    headers={"Origin": config.ALLOWED_ORIGINS[0]})
    assert r.status_code == 400  # reached the endpoint; the reference itself is invalid


def test_cors_does_not_allow_unknown_origin():
    r = client.options("/api/analyze", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_unknown_host_header_rejected():
    assert client.get("/api/health", headers={"Host": "attacker.example"}).status_code == 400


def test_oversized_json_body_rejected():
    r = client.post("/api/explain", content=b"{" + b" " * (config.MAX_JSON_BYTES + 10) + b"}",
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_oversized_upload_rejected_before_reading():
    big = b"0" * (config.MAX_UPLOAD_BYTES + 200 * 1024)
    r = client.post("/api/analyze", files={"file": ("a.pdf", big, "application/pdf")},
                    data={"consent": "true"})
    assert r.status_code == 413


def test_streamed_body_without_length_is_still_capped():
    def chunks():
        for _ in range(100):
            yield b" " * 1024
    r = client.post("/api/explain", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_uploads_are_never_spooled_to_disk():
    assert MultiPartParser.spool_max_size > config.MAX_UPLOAD_BYTES


def test_errors_do_not_leak_internals(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail /etc/passwd")
    monkeypatch.setattr(main, "analyse", boom)
    no_raise = TestClient(app, raise_server_exceptions=False)
    from conftest import document_image
    r = no_raise.post("/api/analyze", files={"file": ("a.jpg", document_image(), "image/jpeg")},
                      data={"consent": "true"})
    assert r.status_code == 500
    assert "secret" not in r.text and "passwd" not in r.text


def test_huge_pdf_page_rejected():
    import pymupdf as fitz
    doc = fitz.open()
    doc.new_page(width=14000, height=14000)
    with pytest.raises(documents.InvalidDocument):
        documents.extract_pdf(doc.tobytes())


def test_rate_limiter_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(main, "_MAX_TRACKED_CLIENTS", 100)
    for i in range(300):
        main._hits[f"10.0.{i // 256}.{i % 256}"]  # empty buckets from many fake clients
    main._rate_limit("1.2.3.4")
    assert len(main._hits) <= 101


def test_keys_are_separated_per_purpose():
    assert keys.derive("a") != keys.derive("b")
    assert explainer._SECRET != keys.derive("identity-ref-fernet")


def test_identity_reference_is_encrypted_and_tamper_proof():
    from conftest import make_id
    offer = identity_check.offer(f"SURNAME\nMOKOENA\nID NO {make_id()}")
    assert offer.ref and make_id() not in offer.ref
    tampered = offer.ref[:-4] + ("AAAA" if offer.ref[-4:] != "AAAA" else "BBBB")
    with pytest.raises(identity_check.InvalidReference):
        identity_check.check(tampered)
