# DocShield SA

**Safer Documents. Smarter Decisions.**

DocShield SA is a "second pair of eyes" for South African SMMEs and admin staff who receive invoices, contracts and
supplier letters from outside senders. Before you click a link or make a payment, it checks the document for:

- **Malicious links**: lookalike bank/SARS/payment-provider domains, link text that hides the real destination,
  punycode, raw IPs, shorteners, free website builders, program downloads, plus optional live threat intelligence
  (Google Safe Browsing, URLhaus, VirusTotal).
- **Hidden AI instructions**: white, invisible, microscopic, covered and off-page text and comments, checked with
  prompt-injection rules and Meta's Prompt Guard 2, then revealed and highlighted on the page.
- **Invoice fraud and Business Email Compromise (BEC) red flags**: "our bank details have changed", urgency and
  threats, "don't call us", crypto/gift-card payments, lookalike email domains, branch codes that belong to another
  bank, invalid VAT numbers, and totals or 15% VAT that don't add up.
- **Dangerous files**: programs disguised as documents, Word macros and remote templates, embedded objects, PDF
  JavaScript and hidden PDF attachments.

The verdict (**Green**, **Amber** or **Red**) comes only from deterministic checks. The optional AI explains the
findings afterwards, never sees the document, and cannot change the result, so a hidden prompt can't talk its way to
"safe". IDs, payslips, bank statements and proof of address are still supported as secondary document types.

> DocShield SA flags risk signals. It cannot prove that a document is safe or genuine. Always confirm bank details by
> phoning the sender on a number you already have.

This is a hackathon prototype: there is no billing, and no accounts.

## Documentation

| Document | For |
| --- | --- |
| [docs/JUDGES_TECHNICAL_BRIEF.md](docs/JUDGES_TECHNICAL_BRIEF.md) and [docs/JUDGES_QUICK_REFERENCE.md](docs/JUDGES_QUICK_REFERENCE.md) | Presenting and answering questions |
| [docs/DEMO_RUNBOOK.md](docs/DEMO_RUNBOOK.md) and [demo_documents/DEMO_MANIFEST.md](demo_documents/DEMO_MANIFEST.md) | Running the live demo |
| [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md), [docs/PROMPT_INJECTION_TEST_REPORT.md](docs/PROMPT_INJECTION_TEST_REPORT.md), [SECURITY.md](SECURITY.md) | Security review and evidence |
| [docs/PRIVACY_AND_POPIA_READINESS.md](docs/PRIVACY_AND_POPIA_READINESS.md) | Data handling and POPIA |
| [docs/TECHNICAL_ARCHITECTURE.md](docs/TECHNICAL_ARCHITECTURE.md) and [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) | How it's built and how it was tested |

## Who it's for

| Audience | Typical use |
| --- | --- |
| **Small business owners (SMMEs)** | Check supplier invoices and "new bank details" letters before paying. |
| **Admin and finance staff** | Screen attachments from unknown senders before clicking links, enabling editing or releasing payments. |
| **Accountants and bookkeepers** | Screen invoices and contracts processed for clients, including hidden instructions aimed at AI summarisers. |

## One upload: automatic document type detection

Users don't pick a document type. After the text is read, `backend/app/classify.py` scores the wording against every
type (invoice, supplier letter, contract, SA ID, payslip, bank statement, proof of address) using weighted keywords
plus structural signals: a valid SA ID number, a run of bank transactions, municipal-account wording. The highest score
wins when it is clearly ahead.

- **Not sure?** The API returns HTTP 422 with `{"code": "needs_document_type", "message", "suggestions"}` and the web
  app asks "What kind of document is this?", with the likeliest types marked **Likely** and *Other document* always
  available.
- **Wrong guess?** The results page shows "Recognised automatically as …" with **Not right? Change type**, which
  re-checks the same file (kept in browser memory only) as the chosen type.
- API clients can still send `document_type` explicitly; `auto` (the default) means detect.

On the 55 demo documents, 53 are recognised automatically, 2 ask the user (a blurry ID and a fake SARS notice), and
none are given the wrong type.

## Documents sent as a download link

Many fraud emails have no attachment, just "click here to download your invoice". On the Scan page choose
**Paste a download link**:

1. **Check link**: the address is checked for phishing tricks and against blocklists, *without opening it*.
2. **Safely download and scan** (optional): the server downloads the link into memory, never on your computer,
   and scans it like an upload. Google Drive, Google Docs, Dropbox, OneDrive and SharePoint share links are turned
   into direct downloads.

If the link leads to a sign-in page instead of a file, the result is RED (credential phishing), unless it is the
real Google/Microsoft/Dropbox sign-in, which means the file is private. Programs and archives are reported, never
unpacked. Server-side downloading is protected against SSRF; see [SECURITY.md](SECURITY.md).

## Live threat intelligence (optional, free keys)

Offline link checks always run. Add any of these free keys to `backend/.env` to also look links up live:

| Key | Provider | Notes |
| --- | --- | --- |
| `GOOGLE_SAFE_BROWSING_KEY` | Google Safe Browsing v4 | Free, non-commercial use. Create a key in Google Cloud and enable the Safe Browsing API. For a paid product, use Google's commercial **Web Risk API** instead. |
| `URLHAUS_AUTH_KEY` | abuse.ch URLhaus | Free Auth-Key from https://auth.abuse.ch/ |
| `VIRUSTOTAL_API_KEY` | VirusTotal v3 | Free key: 4 lookups a minute, non-commercial use only. Lookups are shared with VirusTotal's community. |

Only the link address is sent (scheme, host and path; query strings and fragments are removed because they can
contain personal data). Document text is never sent. Network failures never break a scan; the link simply shows
"lookup failed". `DOCSHIELD_THREAT_INTEL=0` switches live lookups off.

## Supported files

Photos and scans (JPEG, PNG, WEBP, HEIC), **PDF** and **Word (.docx)**, up to 10MB. Files are identified by their
content, not their name. PDFs are limited to 10 pages; password-protected PDFs and macro-enabled Word files are
rejected. Digital PDFs and Word files are read exactly (no OCR); scanned PDFs are OCR'd like photos.

## Hidden-text and prompt-injection screening

Every upload is checked for text that a person viewing or printing it would not see. This is the usual way
instructions are slipped past a human reviewer to an AI screening tool.

| File | Hidden text detected |
| --- | --- |
| PDF (PyMuPDF) | invisible render mode, white-on-white or any colour matching the background (checked against the rendered page), microscopic fonts (<3pt), text covered by a shape or image, text off the page, transparent text, comments/annotations. Invisible OCR layers on scanned pages are recognised and **not** flagged. |
| Word (python-docx) | Word "hidden" formatting, white text, microscopic fonts, text matching its highlight, comments. Style inheritance is resolved. |
| Photos | very faint text revealed by a contrast-boosted OCR pass (only reported when it reads like an instruction) |

Every hidden item, and the visible text in segments, is then checked by the regex injection rules and scored by
**Llama Prompt Guard 2 (22M)**, a small classifier that runs locally on CPU. The result page shows a risk level plus
a **"Hidden text found"** panel that reveals the exact hidden text, why it was hidden, its Prompt Guard score, and
red boxes at its position on the page.

Scoring: hidden text alone adds 20 points (Amber); hidden text that is instruction-like (rules or Prompt Guard ≥ 80%)
adds 40 and, with the rule match, gives Red.

### Turning on Prompt Guard (free)

1. Create a free account at huggingface.co.
2. Open https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-22M and accept the licence (approval is usually quick).
3. Create a read token at https://huggingface.co/settings/tokens and set `HF_TOKEN=` in `backend/.env`.
4. Restart the backend. The first start downloads the model (~90MB); the log then shows `Prompt Guard ready`.

Without the token everything else works and Prompt Guard is reported as off. Built with Llama: Prompt Guard is
licensed under the Llama 4 Community License.

## Home Affairs check (alive / deceased / not registered)

A document can pass every check and still belong to someone else, or to a person who has died. Only the National
Population Register knows that, so after an SA ID scan the results page offers **Check with Home Affairs**.

- **Demo mode (default).** Uses a small register of fictional test IDs (see `test-documents/id_11` and `id_12`).
  Any other ID returns "not in the demo register", never an invented answer. The UI labels every demo result.
- **Privacy.** The browser never receives the full ID number: the scan returns an encrypted reference (derived from
  `DOCSHIELD_SECRET`) that expires after 30 minutes. Each check needs explicit consent and is rate-limited, and only
  IDs that were just scanned can be checked.
- **Going live.** Implement `LiveProvider.lookup()` in `backend/app/identity_check.py` with an authorised provider's
  API (credit bureaus and KYC companies offer Home Affairs-linked checks that return deceased status), then set
  `DOCSHIELD_IDENTITY_PROVIDER=live`. Note that the register can lag a death by a few weeks.

The Green/Amber/Red document result and the Home Affairs result are shown separately.

## Supported documents and checks

Each document type has its own rule set. SA ID validation is **not** forced onto payslips or proof of address; if
an ID number happens to be printed on them it is checked, otherwise it is ignored.

| Document | Checks |
| --- | --- |
| **Invoice or quote** | Invoice structure, subtotal + VAT = total, VAT is 15%, VAT number format (10 digits, starts with 4), not future-dated, plus all business checks below |
| **Supplier letter / contract / other** | Change-of-bank-details wording, urgency and threats, secrecy ("don't call", "reply only by email"), crypto and gift-card payments, free-mail business contacts, lookalike domains within the document, email domains imitating banks, branch code vs bank name |
| **Every document** | Every link checked (offline + optional threat intel), hidden text and prompt injection, active content (macros, remote templates, embedded objects, PDF JavaScript/Launch/attachments), programs disguised as documents refused |
| **SA identity document** | 13-digit structure, valid date of birth, gender and citizenship codes, Luhn checksum, printed date of birth / sex / citizenship status vs the ID number, expected ID wording |
| **Payslip** | Payslip structure, gross − deductions = net, net ≤ gross, UIF ≈ 1% (capped at R177.12), pay date not in the future or stale |
| **Bank statement** | Bank recognised, branch code not belonging to another bank (universal codes for Absa, Capitec, FNB, Nedbank, Standard Bank, Investec, TymeBank, Discovery, African Bank), every transaction changes the running balance by exactly its amount, closing balance matches, transactions in date order, statement recent and not future-dated. Supports `-`, `Cr`/`Dr` and year-less dates. |
| **Proof of address** | Recognised issuer (municipal, utility, bank, telecoms, lease), readable street / town / postal code, statement date within 3 months and not in the future |
| **All documents** | Resolution, focus, lighting (and glare for ID cards), OCR confidence, image-editing software in metadata, error level analysis (supporting evidence only), prompt-injection / manipulation text (including a contrast-boosted pass for faint hidden text) |

### Scoring (deterministic)

Each issue adds fixed risk points. A critical validation failure (e.g. an invalid ID checksum read with good OCR
confidence) forces **Red**. Otherwise: score ≥ 60 → **Red**, ≥ 20 → **Amber**, else **Green**. If OCR is
unavailable the result can never be Green. There is no generative AI anywhere in the decision path.

## Explanations (free by default, Claude optional)

After a scan, users can click **Explain this result** to get a plain-language explanation of each finding and what
to do next. This never changes the Green/Amber/Red result.

- **Free built-in mode (default).** Generated on the server from fixed explanations for every check. No account, no
  cost, works offline, and nothing is sent to any outside service.
- **Claude mode (optional).** Set `ANTHROPIC_API_KEY` and `DOCSHIELD_AI_ENABLED=1` in `backend/.env` and restart. Users
  can then also ask questions. Requires API credit (separate from a Claude Pro subscription). If Claude fails for any
  reason, including no credit, the app falls back to the built-in explanation instead of showing an error.

Safeguards in Claude mode:

- **No document content reaches the AI.** It receives only DocShield's own findings, never the image or OCR text,
  so instructions hidden in a document cannot reach the model.
- **Every digit is redacted** before sending (no ID numbers, dates of birth or salaries leave the server).
- **Signed context.** Findings are HMAC-signed when the scan is produced; edited or invented findings are rejected.
- **Fenced user question.** Max 300 characters, wrapped in data tags with angle brackets neutralised; the system
  prompt tells the model to treat it as data, not instructions.
- **No tools, fixed JSON output schema**, and an output check that removes any sentence naming a different verdict.
- The Green/Amber/Red result shown to users always comes from the deterministic rules, never from the AI.

## Tech stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS (mobile-responsive)
- **Backend:** Python, FastAPI
- **Analysis:** Tesseract OCR (pytesseract), OpenCV, Pillow, NumPy, PyMuPDF, python-docx
- **Injection classifier:** Llama Prompt Guard 2 22M via transformers + PyTorch (CPU)
- **Storage:** none. No database, no files written; images are processed in memory.

## Running locally (Windows 11, no Docker)

Prerequisites: Python 3.11+, Node.js 20+, and Tesseract OCR.

```powershell
# 1. Install Tesseract OCR (once)
winget install --id UB-Mannheim.TesseractOCR
# If it is not found automatically, set: $env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"

# 2. Start the API (terminal 1) -> https://127.0.0.1:8443/docs
#    First run creates backend\.env (with a random secret) and local HTTPS certificates.
.\start-backend.ps1

# 3. Start the web app (terminal 2) -> https://localhost:5180
.\start-frontend.ps1

# 4. Once only: trust the local development CA so the browser shows a padlock
certutil -user -addstore Root backend\certs\dev-ca.pem
```

All traffic is HTTPS, including the hop from the web app's dev server to the API. The local CA can only
vouch for `localhost` addresses. For deployment see [deploy/Caddyfile](deploy/Caddyfile) and [SECURITY.md](SECURITY.md).

Without Tesseract the app still runs, but only image checks are performed and the UI shows a warning.

### Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
```

Tests inject OCR text and mock Claude, so they run without Tesseract or an API key.

Synthetic test documents with expected results are in [test-documents/](test-documents/README.md).

### Configuration (environment variables)

| Variable | Default | Purpose |
| --- | --- | --- |
| `TESSERACT_CMD` | auto-detect | Path to `tesseract.exe` |
| `DOCSHIELD_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `DOCSHIELD_ENV` | `development` | `production` turns on HTTPS-only, HSTS, hides `/docs` and requires `DOCSHIELD_SECRET` |
| `DOCSHIELD_ALLOWED_ORIGINS` | `https://localhost:5180,...` | Websites allowed to call the API (CORS + cross-site request check) |
| `DOCSHIELD_ALLOWED_HOSTS` | `localhost,127.0.0.1,...` | Host names the API answers to |
| `DOCSHIELD_REQUIRE_HTTPS` | `0` (`1` in production and in `start-backend.ps1`) | Refuse plain-HTTP requests |
| `DOCSHIELD_EXPOSE_DOCS` | `1` (`0` in production) | Serve Swagger UI at `/docs` |
| `DOCSHIELD_RATE_LIMIT_PER_MINUTE` | `30` | Scans per client IP per minute |
| `DOCSHIELD_IDENTITY_PROVIDER` | `demo` | `demo`, `live` (after implementing a provider) or `off` |
| `GOOGLE_SAFE_BROWSING_KEY` | unset | Live link checks with Google Safe Browsing |
| `URLHAUS_AUTH_KEY` | unset | Live link checks with URLhaus |
| `VIRUSTOTAL_API_KEY` | unset | Live link checks with VirusTotal (4/min on a free key) |
| `DOCSHIELD_THREAT_INTEL` | `1` | `0` switches live link lookups off (offline checks still run) |
| `HF_TOKEN` | unset | Enables Prompt Guard 2 (gated Hugging Face model) |
| `DOCSHIELD_PROMPT_GUARD` | `1` | `0` switches Prompt Guard off |
| `ANTHROPIC_API_KEY` | unset | Enables optional AI explanations |
| `DOCSHIELD_AI_ENABLED` | `1` | `0` = always use the free built-in explanations, even when a key is set |
| `DOCSHIELD_AI_MODEL` | `claude-opus-5-5` | Claude model for explanations |
| `DOCSHIELD_SECRET` | random per start (required in production) | Master secret; separate keys are derived from it for signing results and encrypting ID references |

## Security and privacy (threat model)

| Threat | Safeguard |
| --- | --- |
| Malware disguised as documents (Spoofing/Tampering) | Files are identified by content and parsed, never opened or executed; Windows/Linux programs are refused; macros, remote templates, PDF JavaScript and attachments are reported as Red. Processing is in memory, and uploads are never spooled to disk. |
| Malicious file uploads | Size limit, structural image verification with Pillow, format allow-list (JPEG/PNG/WEBP), decompression-bomb limit, image re-decoded before analysis |
| Personal data breach (POPIA) | Images and extracted text stay in memory and are discarded after each request. No database or file storage. ID numbers are masked in responses. `Cache-Control: no-store` on all API responses. Browser history stores only type, verdict and date. |
| Prompt injection via document text (Tampering / Elevation of Privilege) | Injection is detected *before* any AI sees anything (hidden-text checks, rules, Prompt Guard 2). Decisions come from deterministic rules, the classifier and threat intel only. Injection phrases (including faint hidden text) are detected and raise the risk score. The optional AI explainer never sees document text. |
| Prompt injection via the AI explainer | Signed + redacted findings only, length-limited fenced question, no tools, schema-validated and filtered output, verdict never taken from the AI |
| Information disclosure to third parties | Only link addresses (no query strings) go to threat-intel providers, and only redacted findings go to the optional AI explainer. |
| Abuse / scraping | Per-IP rate limiting (memory-bounded); explicit POPIA consent required for every scan |
| Eavesdropping / man-in-the-middle | HTTPS on every hop (TLS 1.2 minimum, 1.3 preferred), HSTS with preload, plain HTTP refused, the dev proxy verifies the API's certificate |
| Cross-site attacks (XSS, CSRF, clickjacking) | Strict Content-Security-Policy, cross-site POSTs refused (Origin + Fetch Metadata), `X-Frame-Options: DENY`, React escaping, links shown defanged and never clickable |
| Denial of service | Body size capped before reading, PDF page-size cap, image pixel cap, zip-bomb limits for .docx |

Full vulnerability review: [SECURITY.md](SECURITY.md).

Uploaded documents are **not** sent to any third-party service. The optional AI explainer sends only the redacted
findings list, and only when the user asks for it.

## Deploying to Render

The repository includes a [Dockerfile](Dockerfile) and a Render Blueprint ([render.yaml](render.yaml)). One web
service runs the API and serves the website from the same HTTPS address, so there is no CORS setup.

1. Push the repository to GitHub or GitLab (`backend/.env` and certificates are git-ignored and never uploaded).
2. In Render: **New → Blueprint**, choose the repository. Render reads `render.yaml`.
3. When asked, paste any optional keys (`ANTHROPIC_API_KEY`, threat-intel keys) or leave them blank.
   `DOCSHIELD_SECRET` is generated by Render automatically.
4. Deploy. The site is live at `https://veriguard.onrender.com` (or whatever name Render gives it).

What the setup does:

- **HTTPS:** Render provides the certificate and redirects HTTP. The app trusts Render's `X-Forwarded-Proto`,
  refuses anything not received over HTTPS, and sends HSTS.
- **Allowed hosts and origins:** the `*.onrender.com` address is allowed automatically (`RENDER_EXTERNAL_HOSTNAME`).
  For a custom domain, add it in Render and set `DOCSHIELD_PUBLIC_HOSTS=yourdomain.co.za`.
- **Health check:** Render probes `/healthz`, which returns `ok` and nothing else.
- **OCR:** Tesseract is installed in the image.
- **Non-root:** the container runs as an unprivileged user.
- **Prompt Guard** is off on Render (it needs about 1GB more memory). To turn it on, use a plan with 2GB+ RAM,
  build with `PROMPT_GUARD=1`, and set `DOCSHIELD_PROMPT_GUARD=1` and `HF_TOKEN`.
- **Free plan:** it sleeps after 15 minutes idle, so the first request afterwards is slow. Use a paid plan for real
  customer documents.

Python packages are split: `requirements.txt` (what the server needs), `requirements-promptguard.txt` (optional ML)
and `requirements-dev.txt` (everything, for local development and tests).

## Project structure

```
backend/
  app/
    main.py          FastAPI app, upload handling, rate limiting
    analysis.py      Pipeline: quality -> forensics -> OCR -> rules -> score
    rules.py         Rule sets for SA ID, payslip and proof of address
    documents.py     PDF/Word extraction and hidden-text detection
    manipulation.py  Combines hidden text, injection rules and Prompt Guard
    promptguard.py   Llama Prompt Guard 2 scoring (local, optional)
    identity_check.py  Home Affairs check (demo register + live provider slot)
    links.py           Link extraction + offline phishing checks (lookalikes, mismatched link text...)
    threat_intel.py    Optional Safe Browsing / URLhaus / VirusTotal lookups (links only)
    business.py        Invoice, supplier-letter and contract rules (BEC red flags, VAT, totals)
    classify.py        Automatic document-type detection (asks the user when unsure)
    bank_statement.py  Bank statement rules (running balance, branch codes, dates)
    injection.py     Prompt-injection / manipulation text detector
    explainer.py     Explanations: optional Claude mode with injection safeguards
    explain_builtin.py  Free built-in explanations (default and fallback)
    scoring.py       Green/Amber/Red scoring and recommendations
    forensics.py     Image loading, quality metrics, ELA, metadata
    ocr.py           Tesseract wrapper
    validators/      SA ID, date and amount parsing
  tests/
frontend/
  src/pages/         Home, Scan, Results, History, How It Works, Privacy
  src/components/    Layout, logo, verdict UI
  src/lib/           API client, types, local scan history
```

## Licences of note

- **PyMuPDF** is AGPL-3.0: fine for this hackathon/open-source project; a closed-source commercial product needs an
  Artifex commercial licence or a different PDF library.
- **Llama Prompt Guard 2** is under the Llama 4 Community License ("Built with Llama" is shown in the app footer).
