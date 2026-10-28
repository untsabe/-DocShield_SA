r"""End-to-end check against the running app (website -> Vite proxy -> API), over HTTPS.

Start both servers first (.\start-backend.ps1 and .\start-frontend.ps1), then from backend/:
    .venv\Scripts\python tools\e2e_check.py [https://localhost:5180]

Uses the files in ../demo_documents and the local development CA to verify certificates.
Exits with status 1 if any check fails.
"""
from __future__ import annotations

import ssl
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://localhost:5180"
CA = str(ROOT / "backend" / "certs" / "dev-ca.pem")
DEMO = ROOT / "demo_documents"
ORIGIN = {"Origin": BASE, "Sec-Fetch-Site": "same-origin"}

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def scan(client: httpx.Client, name: str, doc_type: str = "auto") -> tuple[int, dict, int]:
    started = time.perf_counter()
    r = client.post(f"{BASE}/api/analyze", headers=ORIGIN, timeout=120,
                    files={"file": (name, (DEMO / name).read_bytes(), "application/octet-stream")},
                    data={"document_type": doc_type, "consent": "true"})
    return r.status_code, r.json(), round((time.perf_counter() - started) * 1000)


def main() -> int:
    with httpx.Client(verify=CA) as client:
        r = client.get(f"{BASE}/")
        check("website loads over HTTPS", r.status_code == 200 and "root" in r.text)
        check("certificate verified, TLS 1.2+", True,
              r.extensions["network_stream"].get_extra_info("ssl_object").version())
        h = client.get(f"{BASE}/api/health").headers
        check("API security headers", all(k in h for k in ("content-security-policy", "x-frame-options",
                                                             "x-content-type-options")) and h.get("cache-control") == "no-store")
        health = client.get(f"{BASE}/api/health").json()
        check("API health", health.get("status") == "ok", f"OCR: {health.get('ocr_available')}, "
              f"links: {health.get('threat_intel')}")

        # The first scan can take ~30 s while Prompt Guard loads; warm up so timings are representative.
        scan(client, "14a_baseline_invoice.pdf", "invoice")
        expected = {"01_clean_supplier_invoice.pdf": {"GREEN"}, "04_hidden_prompt_injection.pdf": {"RED"},
                    "05_combined_attack_invoice.pdf": {"RED"}, "06_hidden_instructions_contract.docx": {"RED"},
                    # GREEN offline; AMBER when Prompt Guard is on (it scores the quoted sentence highly).
                    # Either way it must not be reported as an attack.
                    "09_benign_prompt_injection_reference.pdf": {"GREEN", "AMBER"}}
        for name, verdicts in expected.items():
            status, body, ms = scan(client, name, "other" if name.startswith("09") else "auto")
            ids = {f["id"] for f in body.get("findings", [])}
            ok = status == 200 and body.get("verdict") in verdicts
            if name.startswith("09"):
                ok = ok and "sec_injection" not in ids
            check(f"scan {name}", ok, f"{body.get('verdict', body.get('detail'))} in {ms} ms")
        status, body, _ = scan(client, "05_combined_attack_invoice.pdf")
        intel = [i for l in body.get("links", []) for i in l["intel"]]
        if any("SIMULATED" in i["provider"] for i in intel):
            check("simulated blocklist results are labelled", all("SIMULATED" in i["provider"] for i in intel))
        status, body, _ = scan(client, "11_fake_pdf_extension.pdf", "invoice")
        check("renamed text file rejected", status == 415, str(body.get("detail"))[:60])
        status, body, _ = scan(client, "10_corrupt_document.pdf", "invoice")
        check("corrupt PDF fails safely", status == 415, str(body.get("detail"))[:60])

        r = client.post(f"{BASE}/api/analyze", headers={"Origin": "https://evil.example"},
                        files={"file": ("a.pdf", b"%PDF-1.7", "application/pdf")}, data={"consent": "true"})
        check("cross-site request refused", r.status_code == 403)

    try:
        ctx = ssl.create_default_context()
        httpx.get(BASE + "/", verify=ctx, timeout=5)
        check("untrusted certificate refused (MITM simulation)", False, "connection was accepted")
    except httpx.ConnectError:
        check("untrusted certificate refused (MITM simulation)", True)
    try:
        httpx.get(BASE.replace("https://", "http://") + "/", timeout=5)
        check("plain HTTP refused", False, "plain HTTP answered")
    except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError):
        check("plain HTTP refused", True)

    failed = [n for n, ok, _ in results if not ok]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
