# Technical architecture

How DocShield SA is actually built, as of 2026-10-28. File paths are relative to the repository root.

## Components and trust boundaries

```mermaid
flowchart LR
    subgraph U["Untrusted: the user's side"]
        B["Browser<br/>React app (frontend/src)"]
        D[/"Uploaded document<br/>(treated as hostile data)"/]
    end

    subgraph S["Trusted: DocShield SA server (backend/app)"]
        SEC["security.py<br/>HTTPS-only, headers, size caps,<br/>cross-site + Host checks"]
        API["main.py<br/>endpoints, consent, rate limit"]
        PARSE["documents.py / forensics.py / ocr.py<br/>parse PDF, Word, images in memory"]
        DET["Detectors<br/>manipulation.py, injection.py, links.py,<br/>business.py, bank_statement.py, rules.py"]
        PG["promptguard.py<br/>Prompt Guard 2 (local, optional)"]
        SCORE["scoring.py<br/>fixed points → GREEN / AMBER / RED"]
        EXP["explainer.py<br/>signed + redacted findings only"]
        FETCH["safe_fetch.py<br/>SSRF-hardened downloader"]
    end

    subgraph X["External, optional"]
        TI["Safe Browsing / URLhaus / VirusTotal<br/>(or offline Demo blocklist, SIMULATED)"]
        AI["Claude (Anthropic)"]
        WEB["Website behind a pasted link"]
    end

    B -- "HTTPS (TLS 1.3)" --> SEC --> API
    D --> B
    API --> PARSE --> DET --> SCORE --> API
    DET --> PG
    DET -- "link addresses, query strings removed" --> TI
    API -- "only when user clicks Explain" --> EXP -- "findings, digits redacted" --> AI
    API -- "only when user clicks Safely download" --> FETCH -- "public HTTPS addresses only" --> WEB
```

**Boundary 1, browser to server.** Everything from the browser is untrusted: the file, the document type, the
consent flag, the explain context. `security.py` runs before the body is read: HTTPS only (production), body size
caps (10 MB uploads, 64 KB JSON), cross-site requests refused, Host header checked. The explain context is accepted
only with a valid HMAC signature made by the server.

**Boundary 2, document to logic.** The document's content never becomes code or instructions. Files are identified by
their bytes (`documents.sniff`), parsed as data, and limited in size, pages (10), page area (40 megapixels),
image pixels (40 megapixels) and zip contents (60 MB, 2 000 entries). Macros, PDF JavaScript and attachments are
reported, never run. The verdict comes from `scoring.py`; no model's output feeds into it.

**Boundary 3, server to outside services.** Only three optional paths leave the server, each shown in the diagram with
what it carries. Outbound HTTPS verifies certificates. The link downloader resolves the host itself, accepts only
public addresses, connects to the exact address it checked, and re-checks every redirect.

## Request flow: `POST /api/analyze`

1. `SecurityMiddleware` checks scheme, origin, Host and size; adds security headers to the response.
2. `main.analyze` refuses without consent, applies the rate limit (30 a minute per client), reads at most 10 MB.
3. `analysis.analyse`:
    1. `documents.sniff` → PDF, Word, or image; programs are refused.
    2. Extract: PDF text layer and links (PyMuPDF), each page rendered to measure visible ink; Word XML
       (python-docx parser with external entities off); photos and scanned pages through Tesseract OCR (30 s timeout).
    3. `classify` detects the document type, or asks the user.
    4. Detectors produce findings, each with an id, status, points and a plain-language reason.
    5. `scoring.score`: under 20 GREEN, 20 to 59 AMBER, 60+ RED; any critical finding is RED.
    6. `explainer.build_context` makes the redacted, signed context for the optional explainer.
4. The response (JSON) goes back to the browser; the upload is dropped.

Link scanning (`/api/link/check`, `/api/link/scan`) uses the same detectors after `safe_fetch` downloads the file.

## Deployment

| Where | How | TLS |
| --- | --- | --- |
| Local development | `start-backend.ps1` (Uvicorn, port 8443) + `start-frontend.ps1` (Vite, port 5180, proxies `/api`) | Every hop HTTPS, using a local CA restricted to localhost names |
| Render | `render.yaml` + `Dockerfile`: one container serves the API and the built website | Render terminates TLS; the container listens on Render's private network |
| Own server | `deploy/Caddyfile` | Caddy obtains certificates and redirects HTTP |
