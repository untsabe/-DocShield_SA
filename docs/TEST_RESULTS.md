# Test results

Run on 2026-10-28 on the team's Windows 11 machine (Python 3.14.3, Node 22.20, Tesseract installed).

| Suite | Result | What it covers |
| --- | --- | --- |
| Backend automated tests (pytest) | **295 passed, 0 failed, 0 skipped** | Detection rules, security controls, attack tests (below) |
| Demo documents (`tools/generate_demo_documents.py`) | **21 PASS, 0 PARTIAL, 0 FAIL** | Each demo file scanned through the API; see [`demo_documents/DEMO_MANIFEST.md`](../demo_documents/DEMO_MANIFEST.md) |
| End-to-end through the running app (`tools/e2e_check.py`) | **15 passed, 0 failed** | Website, Vite proxy and API over HTTPS, as a browser reaches them |
| Frontend build (`npm run build`, includes TypeScript check) | Passed | |
| Frontend lint (`npm run lint`) | 0 errors (3 existing fast-refresh warnings) | |
| `npm audit` | 0 vulnerabilities | |
| `pip-audit` | No known vulnerabilities (run earlier on 2026-10-28) | |
| Frontend unit tests | **None exist** | The UI is covered only by the build, lint and the API-level end-to-end check |
| Browser automation (clicking through the UI) | **Not run** | No browser-automation tool is installed; the demo click-through was not automated |

## Backend tests by file

| File | Tests | Covers |
| --- | --- | --- |
| `test_adversarial.py` | 20 | Judges' red-team questions: verdict integrity, malformed AI output, AI outage, secrets, PDF comment injections, quoted vs real injections, renamed and corrupt files, encrypted PDFs, blocklist timeout, simulated demo blocklist |
| `test_security.py` | 38 | Injection detector, explainer signing, redaction, output filtering, fallbacks |
| `test_http_security.py` | 17 | HTTPS-only, HSTS, headers, cross-site requests, Host header, body limits, no temp files, error leakage, key separation |
| `test_link_scan.py` | 51 | SSRF blocking (private IPs, DNS rebinding, redirects, IPv6 forms), share-link conversion, link outcomes |
| `test_documents.py` | 32 | PDF and Word extraction, each hiding technique, active content, file sniffing |
| `test_business.py` | 45 | Phishing links, invoice totals, bank-change, urgency, secrecy, crypto, false-positive guards |
| `test_bank_statement.py` | 15 | Running balance, closing balance, branch codes, dates |
| `test_rules.py`, `test_validators.py` | 30 | SA ID, payslips, proof of address |
| `test_api.py` | 13 | Consent, file validation, size limits, rate limit, OCR unavailable never GREEN |
| `test_classify.py`, `test_scanner_apps.py`, `test_identity_check.py` | 31 | Type detection, phone-scanner photos, Home Affairs demo |
| `test_deploy.py` | 3 | Production (Render) configuration in a fresh process |

## End-to-end checks (through `https://localhost:5180`)

| Check | Observed |
| --- | --- |
| Website loads over HTTPS, certificate verified | TLS 1.3 |
| API security headers present | CSP, X-Frame-Options, nosniff, `Cache-Control: no-store` |
| Clean invoice | GREEN, 640 ms |
| Hidden prompt injection | RED, 867 ms |
| Combined attack | RED, 764 ms; simulated blocklist result labelled SIMULATED |
| Word contract with hidden instruction | RED, 385 ms |
| Training note quoting an injection | AMBER (Prompt Guard on), not reported as an attack, 326 ms |
| Text file renamed `.pdf`; corrupt PDF | Both rejected (HTTP 415) with a clear message |
| Request from another website | Refused (403) |
| Untrusted certificate (man-in-the-middle simulation) | Connection refused |
| Plain HTTP | Refused |

The first scan after the backend starts took 34.8 s while Prompt Guard loaded its model; later scans took 0.3 to
1 s. Offline (Prompt Guard off), the demo scans took 11 ms to 2.4 s, the slowest being the image-only invoice (OCR).

## Not covered

- Live threat-intelligence APIs (no keys configured), the live Claude API (tested with a fake model) and a live
  Home Affairs provider (demo mode only).
- Concurrency and load testing.
- Repeated-upload memory use beyond the same-document determinism test.

## Rerun everything (PowerShell)

```powershell
# Backend tests
cd C:\Users\untsa\VeriGuard\backend
.\.venv\Scripts\python -m pytest -q

# Demo documents: regenerate, scan, and rewrite DEMO_MANIFEST.md
.\.venv\Scripts\python tools\generate_demo_documents.py

# Frontend build, lint, audit
cd ..\frontend
npm run build; npm run lint; npm audit

# End-to-end: start both servers first (two terminals), then
cd ..; $env:DOCSHIELD_THREAT_INTEL_DEMO = "1"; .\start-backend.ps1     # terminal 1
.\start-frontend.ps1                                                     # terminal 2
cd backend; .\.venv\Scripts\python tools\e2e_check.py                   # terminal 3
```
