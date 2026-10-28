# Privacy and POPIA readiness

Assessed 2026-10-28 from the code in this repository. This is a technical readiness review for the team, **not legal
advice and not a compliance certificate**. DocShield SA is not "POPIA certified" (no such certification exists) and
full compliance also depends on organisational steps listed at the end.

## What happens to a document

| Data | Where it goes | How long it is kept | Evidence |
| --- | --- | --- | --- |
| The uploaded file | Server memory only. Never written to disk: the upload spool limit is above the 10 MB upload limit, so even temporary files are not created | Until the response is sent (typically under 1 s; up to ~3 s for OCR). Python frees the memory afterwards but does not overwrite it | `security.py` (`spool_max_size`), `main.py` (`del data`), `test_uploads_are_never_spooled_to_disk` |
| Text read from the file | Server memory | Same request | `analysis.py` |
| The uploaded file name | Ignored by the server | Not kept | No use of the filename in `backend/app/` |
| Findings, previews, highlighted hidden text | Sent back to the user's browser tab | Until the tab closes or a new scan starts | `frontend/src/lib/scanContext.tsx` |
| Scan history | The user's browser (local storage key `docshield.history.v1`) | Until the user clears it on the History page | Holds a random scan ID, document type, verdict, score, headline, date and number of issues only (`history.ts`) |
| SA ID number (ID scans) | Encrypted (Fernet: AES-128 + HMAC) before it reaches the browser | The reference stops working after 30 minutes | `identity_check.py` |
| Server logs | The host's log store (Render, or the local console) | The host's retention | Request paths, status codes, client IP (Uvicorn access log) and event types. No document text, findings or file names |

## What can leave the server, and when

Nothing below happens unless the feature is switched on or the user asks for it.

| Recipient | What it receives | When | Can it identify a person? |
| --- | --- | --- | --- |
| Google Safe Browsing, URLhaus, VirusTotal | Link addresses found in the document, with query strings and fragments removed | Only if their API keys are set (none are set on this machine or in `render.yaml` defaults) | Possibly, if a person's name is in the link path. VirusTotal shares submissions with its community; DocShield only *looks up* links, it does not submit files |
| Anthropic (Claude) | DocShield's findings with every digit replaced by `[redacted]`, plus the user's question (max 300 characters) | Only if `ANTHROPIC_API_KEY` is set **and** the user clicks "Explain". The live server here runs in free built-in mode | Unlikely; no numbers, no document text. Finding titles can name a bank or document type |
| The website behind a pasted link | An HTTPS request for that address, from the server's IP address | Only when the user clicks "Safely download and scan" | The website learns the link was opened (tracking links can tell the sender) |
| Home Affairs provider | The ID number and surname | Only in `live` mode after explicit consent. Currently `demo`: nothing is sent | Yes, by design |
| Hugging Face | A model download request (no document data) | Once, when Prompt Guard is first switched on | No |

With the optional keys unset and no pasted links, no document content leaves the server.

## Technical safeguards

**Implemented and tested**

- Consent required on every scan, link check and identity check; the server refuses without it (`test_requires_consent`).
- No storage of documents; no database.
- HTTPS for every connection from the browser, TLS 1.2 minimum (1.3 negotiated), HSTS in production, plain HTTP refused.
- Only the site's own address can call the API (CORS allow-list, Origin and Fetch-Metadata checks).
- Request size, page, pixel and zip limits; rate limit of 30 requests a minute per client.
- Secrets kept out of the code and repository; per-purpose keys derived from one master secret.
- Threat-intel lookups strip query strings; the explainer sees redacted findings only.
- Results are labelled as risk signals, not proof of authenticity.

**Partly implemented**

- Rate limiting can be bypassed behind a proxy (see `SECURITY_AUDIT.md`).
- Memory is freed but not overwritten after a scan (a Python limitation).
- The in-app Privacy page explains processing, but there is no full privacy notice yet.

**Not implemented**

- User accounts and access control. Today anyone with the URL can use the service.
- An audit log of who scanned what.

## The eight POPIA conditions

| Condition | Technical position | Still needed (organisational) |
| --- | --- | --- |
| 1. Accountability | Controls documented here and in `SECURITY.md` | Appoint and register an Information Officer |
| 2. Processing limitation | Consent per scan; only the uploaded file is processed; nothing kept | Users need their own lawful basis for documents about other people (tenants, employees) |
| 3. Purpose specification | Purpose stated on the scan page | State it in a privacy notice |
| 4. Further processing limitation | No reuse, training or analytics on documents | None |
| 5. Information quality | Results presented as risk signals with reasons | None |
| 6. Openness | Privacy page in the app | Full privacy notice: operators, transfers, contact details |
| 7. Security safeguards (s19-22) | See above | Written operator agreements (s21) with Render and any enabled provider; breach-notification procedure (s22) |
| 8. Data subject participation | Nothing stored server-side to access or correct | Say so in the privacy notice |

**Cross-border transfers (s72).** The Render Blueprint deploys to Frankfurt (EU). Anthropic, Google and VirusTotal
process data outside South Africa. These transfers need adequate protection (EU law is generally accepted) or
operator agreements or consent. Leaving the optional keys unset avoids them.

## Claims the team should and should not make

| Say | Don't say |
| --- | --- |
| "Documents are processed in memory and not stored; we tested that uploads never reach disk." | "All data is instantly and irrecoverably deleted." |
| "With the optional services off, no document content leaves our server." | "Nothing ever leaves our server." (pasted links and optional keys do) |
| "Designed around POPIA; organisational steps remain before launch." | "POPIA certified" or "100% compliant." |
