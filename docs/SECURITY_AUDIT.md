# DocShield SA: security audit

Audit date: 2026-10-28. Scope: the code in this repository (FastAPI backend in `backend/app/`, React frontend in
`frontend/src/`). This is a code review plus automated attack tests, **not a formal penetration test**.
The earlier review in [`SECURITY.md`](../SECURITY.md) covers transport security and the OWASP Top 10 in more depth.

**Summary:** no Critical issues are open. The largest open risk is that the service has no login (High, for any
public deployment). Seventeen issues were found and fixed, each with a test. Test evidence is in
[`TEST_RESULTS.md`](TEST_RESULTS.md).

## Stack (as found)

| Part | What it is |
| --- | --- |
| Backend | Python 3.14 (Docker image: 3.13), FastAPI 0.162, Uvicorn; PyMuPDF 2.0 (PDF), python-docx (Word), Pillow 13 + OpenCV 5 (images), Tesseract via pytesseract (OCR) |
| Frontend | React 19, TypeScript 7, Vite 8, Tailwind 3 |
| AI | Optional: Claude for explanations only; Meta Prompt Guard 2 (22M, local) as one injection signal |
| Storage | None. No database; uploads are processed in memory |
| Auth | None |
| Entry points | `backend/app/main.py`: `GET /api/health`, `GET /healthz`, `POST /api/analyze`, `POST /api/explain`, `POST /api/verify-identity`, `POST /api/link/check`, `POST /api/link/scan` |

## Capabilities

| Capability | Status | Evidence |
| --- | --- | --- |
| Upload PDF, DOCX, JPG/PNG/WEBP/HEIC | IMPLEMENTED AND TESTED | `documents.sniff`, `forensics.load_image`; `test_documents.py`, `test_api.py` |
| File type checked by content, not name | IMPLEMENTED AND TESTED | `documents.sniff`; `test_text_file_renamed_to_pdf_is_rejected` |
| Text and hyperlink extraction (PDF annotations, DOCX relationships, plain text) | IMPLEMENTED AND TESTED | `documents.extract_pdf/_docx_links`, `links.find_in_text`; `test_business.py` |
| Link text that differs from the real destination | IMPLEMENTED AND TESTED | `links.assess`; `test_word_hyperlink_text_mismatch`, pitch demo test |
| Hidden text: white, invisible, tiny, covered, off-page (PDF); hidden, white, tiny, comment (Word) | IMPLEMENTED AND TESTED | `documents.py` (renders the page and measures ink); `test_each_pdf_hiding_technique_is_found`, `test_each_word_hiding_technique_is_found` |
| Hidden text in PDF comment annotations | IMPLEMENTED AND TESTED | `test_injection_in_pdf_comment_annotation_is_found` |
| Prompt-injection detection (rules + optional Prompt Guard 2) | IMPLEMENTED AND TESTED | `injection.py`, `manipulation.py`, `promptguard.py`; [`PROMPT_INJECTION_TEST_REPORT.md`](PROMPT_INJECTION_TEST_REPORT.md) |
| Quoted, educational mentions told apart from attacks | IMPLEMENTED AND TESTED | `manipulation._only_quoted_discussion`; `test_educational_quotation_is_not_treated_as_an_attack` |
| Base64 or other encoded injections | NOT IMPLEMENTED | Rules read plain text only |
| Invoice fraud wording (bank change, urgency, secrecy, approval bypass, crypto) | IMPLEMENTED AND TESTED | `business.py`; `test_business.py` |
| Branch code vs bank, invoice totals and VAT | IMPLEMENTED AND TESTED | `business.py`, `bank_statement.py` |
| Comparing an invoice with a previous one | NOT IMPLEMENTED | Demo pair `14a`/`14b` documents this |
| Macros, PDF JavaScript, remote templates, embedded objects | IMPLEMENTED AND TESTED | `documents._docx_active_content`, PDF action scan; `test_pdf_javascript_is_red`, `test_macro_document_flagged` |
| Deterministic scoring, AI cannot change verdict | IMPLEMENTED AND TESTED | `scoring.py`, `explainer.py`; `test_model_saying_safe_cannot_change_the_verdict` |
| Live link blocklists (Safe Browsing, URLhaus, VirusTotal) | IMPLEMENTED BUT NOT VERIFIED | `threat_intel.py`; no API keys configured on this machine, so not called live |
| Offline demo blocklist (labelled SIMULATED) | IMPLEMENTED AND TESTED | `threat_intel._demo`; `test_demo_blocklist_is_offline_and_labelled` |
| Documents sent as download links (SSRF-safe download) | IMPLEMENTED AND TESTED | `link_scan.py`, `safe_fetch.py`; `test_link_scan.py` (51 tests), live tests against `localtest.me` and bad certificates |
| OCR for photos and scanned PDFs | IMPLEMENTED AND TESTED | `ocr.py` (30 s timeout); demo `13_image_only_invoice.pdf` |
| Plain-language explanations (built-in; Claude optional) | IMPLEMENTED AND TESTED | `explain_builtin.py`, `explainer.py`; Claude path tested with a fake model, not called live |
| Home Affairs identity check | PARTIALLY IMPLEMENTED | Demo provider only (`identity_check.py`) |
| Login, per-user isolation | NOT IMPLEMENTED | No accounts exist, so there is no cross-user data to isolate |
| Distinct "scan failed" state | IMPLEMENTED AND TESTED | Failed scans return an HTTP error with a message and never a verdict; unreadable text can't be GREEN (`test_ocr_unavailable_never_green`) |

## Issues found and fixed

| # | Component | Issue | Severity | Fix (file) | Verified by |
| --- | --- | --- | --- | --- | --- |
| 1 | Transport | All hops used plain HTTP | High | HTTPS everywhere, HSTS in production, HTTP refused (`security.py`, `start-*.ps1`, `vite.config.ts`) | `test_http_security.py`, `tools/e2e_check.py` |
| 2 | Upload handling | Uploads over 1 MB were written to temporary files on disk | High | Multipart spool limit raised above the upload limit (`security.py`) | `test_uploads_are_never_spooled_to_disk` |
| 3 | Upload handling | Whole body read before the size check | Medium | ASGI middleware caps by Content-Length and while streaming (`security.py`) | `test_oversized_upload_rejected_before_reading`, `test_streamed_body_without_length_is_still_capped` |
| 4 | PDF parsing | A huge page size rendered to a multi-GB image | Medium | 40-megapixel render cap (`documents.py`) | `test_huge_pdf_page_rejected` |
| 5 | Access control | Any website could make a visitor's browser post to the API | Medium | Origin allow-list + Fetch-Metadata check (`security.py`) | `test_cross_origin_post_blocked` |
| 6 | Configuration | Host header not validated | Medium | `TrustedHostMiddleware` (`main.py`) | `test_unknown_host_header_rejected` |
| 7 | Configuration | Missing CSP, framing, HSTS and isolation headers | Medium | `security.py` | `test_security_headers_on_every_response` |
| 8 | Cryptography | One optional secret used for both signing and encryption | Medium | HKDF per-purpose keys; production refuses to start without a 32+ character secret (`keys.py`, `config.py`) | `test_keys_are_separated_per_purpose`, `test_deploy.py` |
| 9 | Detection | Common bank-change wording missed ("details have recently changed", "use the new account", "no need to phone", "don't follow your usual approval process") | Medium | Wider patterns (`business.py`) | `test_bank_change_wording_variants`, `test_discouraging_verification_is_flagged`, false-positive guard `test_normal_invoice_wording_not_flagged` |
| 10 | Configuration | CORS allowed any request header | Low | `Content-Type` only, no credentials (`main.py`) | `test_cors_does_not_allow_unknown_origin` |
| 11 | Configuration | Swagger docs public | Low | Hidden in production (`config.py`) | `test_deploy.py` |
| 12 | Availability | Rate-limiter memory could grow without bound | Low | Pruned above 10 000 clients (`main.py`) | `test_rate_limiter_memory_is_bounded` |
| 13 | Error handling | Unexpected errors could expose internals | Low | Generic JSON handler, type-only logging (`main.py`) | `test_errors_do_not_leak_internals` |
| 14 | Error handling | Corrupt `.docx` raised a 500 error | Low | Returned as 415 (`main.py`) | `test_corrupt_pdf_fails_safely` and related |
| 15 | Detection | Training material quoting an injection was reported as an attack | Low | Quoted-discussion rule; hidden text never qualifies (`manipulation.py`) | `test_educational_quotation_is_not_treated_as_an_attack`, `test_hidden_text_never_gets_the_quotation_exception` |
| 16 | Usability | A text file renamed `.pdf` was rejected as "not a readable image" | Low | Clear message (`forensics.py`) | demo `11_fake_pdf_extension.pdf` |
| 17 | Development | Dev servers sent HSTS for `localhost`, locking other local projects to HTTPS | Low | HSTS only in production; `max-age=0` in development (`security.py`, `vite.config.ts`) | `test_hsts_only_in_production` |

## Open risks

| Risk | Severity | Why it matters | Recommended fix |
| --- | --- | --- | --- |
| No authentication | High (public deployment) | Anyone with the URL can scan documents; fraudsters could use it to test fake documents | Sign-in for staff, API keys for agents, per-account rate limits |
| Rate limit can be bypassed behind Render's proxy | Medium | A client can add entries to `X-Forwarded-For` | Rate limiting at the edge (for example Cloudflare) |
| No CPU time limit on PDF/Word parsing | Medium | Size, page, pixel and zip limits bound the work, but a crafted file could still be slow | Parse in a separate worker process with a hard timeout |
| Parsers run in the API process (no sandbox) | Medium | A bug in PyMuPDF (a C library) would affect the server | Separate low-privilege worker process; the container already runs as non-root |
| Encoded or non-English injections | Medium | Rules read plain English text; Prompt Guard 2 covers some other phrasing | Decode common encodings before scanning; multilingual rules |
| Prompt Guard first-load delay (~35 s) | Low | The first scan after start-up is slow | Warm up once before use (see `DEMO_RUNBOOK.md`) |
| Docker build installs version ranges | Low | The deployed versions may differ from the audited ones | Install with `-c requirements.lock.txt` |

## Dependencies

- `npm audit` (2026-10-28): 0 vulnerabilities.
- `pip-audit` (2026-10-28, earlier today): no known vulnerabilities. `torch` (CPU build) can't be audited from PyPI.
- No secrets in the repository or git history (checked for Anthropic, Hugging Face and Google key patterns); `backend/.env` and `backend/certs/` are git-ignored.
