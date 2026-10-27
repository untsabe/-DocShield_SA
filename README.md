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

## Supported documents and checks

Each document type has its own rule set. SA ID validation is **not** forced onto payslips or proof of address; if
an ID number happens to be printed on them it is checked, otherwise it is ignored.

| Document | Checks |
| --- | --- |
| **SA identity document** | 13-digit structure, valid date of birth, gender and citizenship codes, Luhn checksum, printed date of birth / sex / citizenship status vs the ID number, expected ID wording |
| **Payslip** | Payslip structure, gross − deductions = net, net ≤ gross, UIF ≈ 1% (capped at R177.12), pay date not in the future or stale |
| **Proof of address** | Recognised issuer (municipal, utility, bank, telecoms, lease), readable street / town / postal code, statement date within 3 months and not in the future |
| **All documents** | Resolution, focus, lighting (and glare for ID cards), OCR confidence, image-editing software in metadata, error level analysis (supporting evidence only) |

### Scoring (deterministic)

Each issue adds fixed risk points. A critical validation failure (e.g. an invalid ID checksum read with good OCR
confidence) forces **Red**. Otherwise: score ≥ 60 → **Red**, ≥ 20 → **Amber**, else **Green**. If OCR is
unavailable the result can never be Green. There is no generative AI anywhere in the decision path.

## Tech stack

- **Frontend:** React, Vite, TypeScript, Tailwind CSS (mobile-responsive)
- **Backend:** Python, FastAPI
- **Analysis:** Tesseract OCR (pytesseract), OpenCV, Pillow, NumPy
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

Tests inject OCR text, so they run without Tesseract installed.

### Configuration (environment variables)

| Variable | Default | Purpose |
| --- | --- | --- |
| `TESSERACT_CMD` | auto-detect | Path to `tesseract.exe` |
| `DOCSHIELD_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `DOCSHIELD_ALLOWED_ORIGINS` | `http://localhost:5180,...` | CORS origins |
| `DOCSHIELD_RATE_LIMIT_PER_MINUTE` | `30` | Scans per client IP per minute |

## Security and privacy (threat model)

| Threat | Safeguard |
| --- | --- |
| Malicious file uploads | Size limit, structural image verification with Pillow, format allow-list (JPEG/PNG/WEBP), decompression-bomb limit, image re-decoded before analysis |
| Personal data breach (POPIA) | Images and extracted text stay in memory and are discarded after each request. No database or file storage. ID numbers are masked in responses. `Cache-Control: no-store` on all API responses. Browser history stores only type, verdict and date. |
| Prompt injection via document text | Decisions come from deterministic OCR, rules and image analysis only. No LLM is used. |
| Abuse / scraping | Per-IP rate limiting; explicit POPIA consent required for every scan |

Uploaded documents are **not** sent to any third-party service.

## Project structure

```
backend/
  app/
    main.py          FastAPI app, upload handling, rate limiting
    analysis.py      Pipeline: quality -> forensics -> OCR -> rules -> score
    rules.py         Rule sets for SA ID, payslip and proof of address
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
