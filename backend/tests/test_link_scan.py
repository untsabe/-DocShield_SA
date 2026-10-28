"""Documents that arrive as a download link: stage 1 checks, SSRF-safe download, outcomes."""
import socket
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import link_scan, main, safe_fetch
from app.main import app

client = TestClient(app)
DOCS = Path(__file__).resolve().parents[2] / "test-documents"


def setup_function():
    main._hits.clear()


def fake_fetch(monkeypatch, data: bytes, ctype: str = "application/pdf", final=None, redirects=(), filename=None):
    calls = []

    def fetch(url):
        calls.append(url)
        return safe_fetch.Fetched(data=data, final_url=final or url, content_type=ctype,
                                  filename=filename, redirects=list(redirects))
    monkeypatch.setattr(safe_fetch, "fetch", fetch)
    return calls


# ------------------------------------------------------------------ SSRF address checks

@pytest.mark.parametrize("url", [
    "http://example.com/invoice.pdf",            # not https
    "https://localhost/x", "https://intranet/x", "https://files.corp/x", "https://nas.local/x",
    "https://127.0.0.1/x", "https://10.1.2.3/x", "https://192.168.0.10/x", "https://172.16.5.4/x",
    "https://169.254.169.254/latest/meta-data/",  # cloud metadata
    "https://100.64.0.1/x",                      # carrier-grade NAT
    "https://[::1]/x", "https://[::ffff:127.0.0.1]/x", "https://[fd00::1]/x", "https://[fe80::1]/x",
    "https://[2002:7f00:1::]/x",                 # 6to4 wrapping 127.0.0.1
    "https://[64:ff9b::a00:1]/x",                # NAT64 wrapping 10.0.0.1
    "https://0.0.0.0/x", "https://user:pw@example.com/x", "https://example.com:8080/x",
    "ftp://example.com/x", "file:///etc/passwd", "javascript:alert(1)",
])
def test_unsafe_addresses_blocked(url):
    with pytest.raises(safe_fetch.FetchBlocked):
        safe_fetch.check_url(url)


def test_public_https_allowed():
    assert safe_fetch.check_url("https://example.com/a.pdf") == "https://example.com/a.pdf"


def test_dns_that_resolves_to_private_address_is_blocked(monkeypatch):
    # e.g. localtest.me, or a rebinding domain an attacker controls
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 443))])
    with pytest.raises(safe_fetch.FetchBlocked):
        safe_fetch.resolve_public("evil.example.com", 443)


def test_any_private_address_in_dns_answer_is_blocked(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("10.0.0.5", 443))])
    with pytest.raises(safe_fetch.FetchBlocked):
        safe_fetch.resolve_public("mixed.example.com", 443)


def test_connection_goes_to_the_checked_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    seen = {}

    class Inner:
        def connect_tcp(self, host, port, **kw):
            seen["host"] = host
            return "stream"
    backend = safe_fetch._PublicOnlyBackend()
    backend._inner = Inner()
    assert backend.connect_tcp("example.com", 443) == "stream"
    assert seen["host"] == "93.184.216.34"  # never re-resolved by name


class FakeResponse:
    def __init__(self, status, headers, body=b""):
        self.status, self.headers, self._body = status, headers, body

    def iter_stream(self):
        yield self._body


class FakePool:
    script: list = []

    def __init__(self, **kw):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @contextmanager
    def stream(self, method, url, headers=None, extensions=None):
        yield FakePool.script.pop(0)


def test_redirect_into_private_network_blocked(monkeypatch):
    monkeypatch.setattr(safe_fetch.httpcore, "ConnectionPool", FakePool)
    FakePool.script = [FakeResponse(302, [(b"Location", b"https://169.254.169.254/latest/")])]
    with pytest.raises(safe_fetch.FetchBlocked):
        safe_fetch.fetch("https://example.com/invoice")


def test_redirect_loop_limited(monkeypatch):
    monkeypatch.setattr(safe_fetch.httpcore, "ConnectionPool", FakePool)
    FakePool.script = [FakeResponse(302, [(b"Location", f"https://example.com/{i}".encode())]) for i in range(10)]
    with pytest.raises(safe_fetch.FetchBlocked):
        safe_fetch.fetch("https://example.com/start")


def test_oversized_download_refused(monkeypatch):
    monkeypatch.setattr(safe_fetch.httpcore, "ConnectionPool", FakePool)
    FakePool.script = [FakeResponse(200, [(b"Content-Type", b"application/pdf"),
                                          (b"Content-Length", str(safe_fetch.MAX_BYTES + 1).encode())])]
    with pytest.raises(safe_fetch.TooLarge):
        safe_fetch.fetch("https://example.com/big.pdf")


def test_compressed_response_refused(monkeypatch):
    monkeypatch.setattr(safe_fetch.httpcore, "ConnectionPool", FakePool)
    FakePool.script = [FakeResponse(200, [(b"Content-Type", b"application/pdf"), (b"Content-Encoding", b"gzip")])]
    with pytest.raises(safe_fetch.FetchFailed):
        safe_fetch.fetch("https://example.com/a.pdf")


def test_follows_safe_redirect_and_downloads(monkeypatch):
    monkeypatch.setattr(safe_fetch.httpcore, "ConnectionPool", FakePool)
    FakePool.script = [FakeResponse(302, [(b"Location", b"/files/a.pdf")]),
                       FakeResponse(200, [(b"Content-Type", b"application/pdf"),
                                          (b"Content-Disposition", b'attachment; filename="Invoice 42.pdf"')],
                                    b"%PDF-1.7 ...")]
    f = safe_fetch.fetch("https://example.com/dl")
    assert f.final_url == "https://example.com/files/a.pdf" and f.redirects == [f.final_url]
    assert f.filename == "Invoice 42.pdf" and f.data.startswith(b"%PDF")


# ------------------------------------------------------------------ share links

@pytest.mark.parametrize("url,expected,service", [
    ("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view?usp=sharing",
     "https://drive.google.com/uc?export=download&id=1AbCdEfGhIjKlMnOp", "Google Drive"),
    ("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp",
     "https://drive.google.com/uc?export=download&id=1AbCdEfGhIjKlMnOp", "Google Drive"),
    ("https://docs.google.com/document/d/1AbCdEfGhIjKlMnOp/edit",
     "https://docs.google.com/document/d/1AbCdEfGhIjKlMnOp/export?format=pdf", "Google Docs"),
    ("https://www.dropbox.com/scl/fi/abc/inv.pdf?rlkey=xyz&dl=0",
     "https://www.dropbox.com/scl/fi/abc/inv.pdf?rlkey=xyz&dl=1", "Dropbox"),
])
def test_share_links_converted(url, expected, service):
    assert safe_fetch.direct_download(url) == (expected, service)


def test_lookalike_share_host_not_converted():
    url = "https://drive.google.com.evil.example/file/d/1AbCdEfGhIjKlMnOp/view"
    assert safe_fetch.direct_download(url) == (url, None)


# ------------------------------------------------------------------ stage 1

def test_stage1_never_downloads(monkeypatch):
    calls = fake_fetch(monkeypatch, b"%PDF")
    r = link_scan.check_link("drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view")
    assert calls == [] and r.can_fetch and r.service == "Google Drive"
    assert r.url.startswith("https://")


def test_stage1_dangerous_link_not_fetchable():
    r = link_scan.check_link("https://absa-secure-login.xyz/invoice.pdf")
    assert r.verdict == "RED" and not r.can_fetch


def test_stage1_http_link_not_fetchable():
    r = link_scan.check_link("http://supplier.example.com/invoice.pdf")
    assert not r.can_fetch


def test_stage1_api_requires_consent():
    assert client.post("/api/link/check", json={"url": "https://example.com/a.pdf", "consent": False}).status_code == 400


# ------------------------------------------------------------------ stage 2 outcomes

def test_pdf_from_link_gets_full_scan(monkeypatch):
    fake_fetch(monkeypatch, (DOCS / "invoice_01_clean_green.pdf").read_bytes())
    r = client.post("/api/link/scan", json={"url": "https://supplier.example.com/inv.pdf", "consent": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outcome"] == "document" and body["document"]["source"]["url"].startswith("https://supplier")
    assert any(l["location"] == "Pasted link" for l in body["document"]["links"])


def test_fake_login_page_is_red(monkeypatch):
    page = b"""<!doctype html><html><title>Microsoft 365 - View shared document</title>
    <form><input type="email"><input type="password" name="pw"></form></html>"""
    fake_fetch(monkeypatch, page, "text/html", final="https://docs-share-view.example.com/login")
    r = link_scan.scan_link("https://docs-share-view.example.com/doc", None)
    assert r.outcome == "login_page" and r.verdict == "RED"
    assert any("Microsoft" in f.detail for f in r.findings)


def test_real_sign_in_page_means_private_file(monkeypatch):
    page = b"<html><title>Sign in - Google Accounts</title><input type=password></html>"
    fake_fetch(monkeypatch, page, "text/html", final="https://accounts.google.com/ServiceLogin")
    r = link_scan.scan_link("https://drive.google.com/file/d/1AbCdEfGhIjKlMnOp/view", None)
    assert r.outcome == "sign_in_required" and r.verdict == "AMBER"


def test_plain_web_page_is_amber(monkeypatch):
    fake_fetch(monkeypatch, b"<html><title>Your document</title><a href='/x'>View document</a></html>", "text/html")
    r = link_scan.scan_link("https://files.example.com/doc", None)
    assert r.outcome == "web_page" and r.verdict == "AMBER"


def test_program_download_is_red(monkeypatch):
    fake_fetch(monkeypatch, b"MZ\x90\x00" + b"\x00" * 100, "application/octet-stream", filename="Invoice.pdf.exe")
    r = link_scan.scan_link("https://files.example.com/invoice", None)
    assert r.outcome == "program" and r.verdict == "RED"


def test_script_by_name_is_red(monkeypatch):
    fake_fetch(monkeypatch, b"var x = 1;", "text/plain", filename="statement.js")
    assert link_scan.scan_link("https://files.example.com/statement", None).outcome == "program"


def test_zip_archive_reported_not_unpacked(monkeypatch):
    fake_fetch(monkeypatch, b"PK\x03\x04" + b"\x00" * 26 + b"invoice.exe", "application/zip")
    r = link_scan.scan_link("https://files.example.com/invoice", None)
    assert r.outcome == "archive" and r.verdict in ("AMBER", "RED")


def test_blocked_download_reported(monkeypatch):
    def fetch(url):
        raise safe_fetch.FetchBlocked("The link points to a private or internal network address.")
    monkeypatch.setattr(safe_fetch, "fetch", fetch)
    r = link_scan.scan_link("https://evil.example.com/doc", None)
    assert r.outcome == "blocked" and r.verdict == "RED"


def test_dangerous_link_never_fetched(monkeypatch):
    calls = fake_fetch(monkeypatch, b"%PDF")
    r = link_scan.scan_link("https://absa-secure-login.xyz/invoice.pdf", None)
    assert calls == [] and r.outcome == "blocked" and r.verdict == "RED"


def test_link_scan_cross_origin_blocked():
    r = client.post("/api/link/scan", json={"url": "https://example.com/a.pdf", "consent": True},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
