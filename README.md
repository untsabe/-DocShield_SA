# DocShield SA

**Safer Documents. Smarter Decisions.**

DocShield SA is a privacy-focused document fraud screening platform that helps South Africans spot possible
document tampering, inconsistent information and validation failures. It combines Tesseract OCR, South African ID
validation rules, date and amount consistency checks, and image forensics to give an explainable **Green**, **Amber**
or **Red** assessment.

> DocShield SA does not authenticate identities or conclusively determine whether a document is forged. It
> highlights potential issues so people can decide what needs independent verification.

## Who it's for

| Audience | Typical use |
| --- | --- |
| **Business owners and SMMEs** | Screen IDs and supporting documents from employees, applicants or business contacts. |
| **Real estate agencies** | First-pass checks on application packs: IDs, payslips and proof of address. |
| **Individual landlords** | Check documents received by WhatsApp or email for readability, valid ID numbers and signs of editing. |
| **HR teams and other professionals** | Preliminary screening where they are authorised to process the document. |

No account or industry selection is needed to scan a document.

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

## Supported documents and checks

Each document type has its own rule set. SA ID validation is **not** forced onto payslips or proof of address; if
an ID number happens to be printed on them it is checked, otherwise it is ignored.

| Document | Checks |
| --- | --- |
| **SA identity document** | 13-digit structure, valid date of birth, gender and citizenship codes, Luhn checksum, printed date of birth / sex / citizenship status vs the ID number, expected ID wording |
| **Payslip** | Payslip structure, gross − deductions = net, net ≤ gross, UIF ≈ 1% (capped at R177.12), pay date not in the future or stale |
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

# 2. Start the API (terminal 1) -> http://127.0.0.1:8000/docs
.\start-backend.ps1

# 3. Start the web app (terminal 2) -> http://localhost:5180
.\start-frontend.ps1
```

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
| `DOCSHIELD_ALLOWED_ORIGINS` | `http://localhost:5180,...` | CORS origins |
| `DOCSHIELD_RATE_LIMIT_PER_MINUTE` | `30` | Scans per client IP per minute |
| `HF_TOKEN` | unset | Enables Prompt Guard 2 (gated Hugging Face model) |
| `DOCSHIELD_PROMPT_GUARD` | `1` | `0` switches Prompt Guard off |
| `ANTHROPIC_API_KEY` | unset | Enables optional AI explanations |
| `DOCSHIELD_AI_ENABLED` | `1` | `0` = always use the free built-in explanations, even when a key is set |
| `DOCSHIELD_AI_MODEL` | `claude-opus-5-5` | Claude model for explanations |
| `DOCSHIELD_SECRET` | random per start | Signing key for AI context; set it to keep results explainable across restarts |

## Security and privacy (threat model)

| Threat | Safeguard |
| --- | --- |
| Malicious file uploads | Size limit, structural image verification with Pillow, format allow-list (JPEG/PNG/WEBP), decompression-bomb limit, image re-decoded before analysis |
| Personal data breach (POPIA) | Images and extracted text stay in memory and are discarded after each request. No database or file storage. ID numbers are masked in responses. `Cache-Control: no-store` on all API responses. Browser history stores only type, verdict and date. |
| Prompt injection via document text | Decisions come from deterministic OCR, rules and image analysis only. Injection phrases (including faint hidden text) are detected and raise the risk score. The optional AI explainer never sees document text. |
| Prompt injection via the AI explainer | Signed + redacted findings only, length-limited fenced question, no tools, schema-validated and filtered output, verdict never taken from the AI |
| Abuse / scraping | Per-IP rate limiting; explicit POPIA consent required for every scan |

Uploaded documents are **not** sent to any third-party service. The optional AI explainer sends only the redacted
findings list, and only when the user asks for it.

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
