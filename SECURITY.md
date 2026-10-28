# Security review: VeriGuard / DocShield SA

Reviewed 2026-10-28 against the OWASP Top 10 (2021), plus transport security and data at rest.
Every fix listed as **Fixed** has an automated test in `backend/tests/test_http_security.py`
or was checked end to end against a running server.

## How data flows

```
Browser ──HTTPS──▶ Web server (Vite in dev, Caddy in production) ──HTTPS / loopback──▶ API (FastAPI)
                                                                                     │
                                                       HTTPS, certificate verified ──┘──▶ Claude, Safe Browsing,
                                                                                          URLhaus, VirusTotal
```

There are no user accounts, cookies or database. Uploaded documents live in memory for the
length of one request.

## 1. Data in transit and man-in-the-middle attacks

| Vulnerability found | Risk | Status |
| --- | --- | --- |
| Browser, dev server and API all used plain HTTP | Anyone on the same network (café Wi-Fi, a compromised router) could read uploaded IDs and payslips or change results | **Fixed**: HTTPS on every hop. TLS 1.2 minimum, TLS 1.3 negotiated in testing (`TLS_AES_256_GCM_SHA384`) |
| No HSTS | An attacker could downgrade a first visit to HTTP (SSL stripping) | **Fixed**: `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload` |
| API accepted plain HTTP | Misconfigured proxies could leak traffic | **Fixed**: `DOCSHIELD_REQUIRE_HTTPS=1` refuses HTTP (on by default in production and in `start-backend.ps1`) |
| Dev proxy to the API did not check certificates | A fake API could sit in the middle | **Fixed**: Vite verifies the API certificate against the local CA (`secure: true` plus a pinned CA agent) |
| Mixed content | An `http://` resource on an HTTPS page can be tampered with | **Fixed**: CSP `upgrade-insecure-requests`; the CSP only allows the site itself and Google Fonts over HTTPS |
| Requests could follow redirects | A redirect could bounce data to another server | **Fixed**: the frontend uses `redirect: 'error'`, `mode: 'same-origin'`, `credentials: 'omit'` |
| Outbound calls | Calls to Claude and threat-intel providers could be intercepted | Already safe: `httpx` and the Anthropic SDK verify certificates by default, and no code turns that off |

Tested man-in-the-middle scenarios. Each connection was **refused**:
- plain HTTP to the API
- a TLS 1.1 handshake
- a server certificate signed by an unknown CA (what an interceptor presents)

**Why there is no certificate pinning in the browser.** Browsers removed HPKP because a wrong pin
locks users out for months. HTTPS + HSTS preload + Certificate Transparency (enforced by Chrome,
Edge and Safari) is the current standard. To harden further in production:
1. Submit the domain to <https://hstspreload.org> so browsers never try HTTP.
2. Add a DNS CAA record so only your CA can issue certificates for the domain:
   `veriguard.example.co.za. CAA 0 issue "letsencrypt.org"`
3. Watch Certificate Transparency logs for unexpected certificates (for example crt.sh or Cloudflare CT monitoring).

**The local development CA** (`backend/tools/make_dev_certs.py`) carries a critical *name constraint*. It can
only sign certificates for `localhost`, `127.0.0.0/8` and `::1`. Trusting it on your machine cannot be abused
to impersonate a real website, even if its key leaked.

## 2. Data at rest

| Vulnerability found | Risk | Status |
| --- | --- | --- |
| Uploads over 1MB were written to a temp file by Starlette | ID documents could be recovered from disk after deletion | **Fixed**: the multipart spool limit is raised above the upload limit, so files stay in memory only |
| `backend/.env` (API keys) readable by other local accounts | Key theft on a shared machine | **Fixed** for new installs: `start-backend.ps1` restricts the file to the current user (`icacls`) |
| `DOCSHIELD_SECRET` optional, and one secret used for both signing and encryption | Weak or reused keys | **Fixed**: required (32+ chars) in production. HKDF derives a separate key per purpose (HMAC for scan results, Fernet for ID references) |
| TLS private keys could be committed | Key leak | **Fixed**: `backend/certs/`, `*.pem`, `*.key`, `*.pfx` and `.env.*` are git-ignored. Git history was scanned and contains no API keys |
| Browser history (`localStorage`) | Readable by anyone using the same browser | Accepted: it holds only document type, verdict, score and date (no names, numbers or images), and users can clear it on the History page |
| ID numbers held by the browser | Exposure in browser memory or devtools | Already safe: the browser only gets an encrypted, tamper-proof reference (Fernet: AES-128-CBC + HMAC-SHA256) that expires after 30 minutes |
| Logs | Personal data in log files | Already safe: logs record event types and paths only, never document text, and errors log the exception type only |

Python cannot reliably wipe memory, so an uploaded document can stay in RAM until the garbage collector reuses it.
On a shared server, use full-disk encryption (BitLocker / LUKS) and turn off swap or encrypt it.

## 3. OWASP Top 10

| OWASP category | What was checked | Finding and status |
| --- | --- | --- |
| **A01 Broken Access Control** | CORS, cross-site requests, identity lookups | CORS allowed any request header: **fixed** (`Content-Type` only, no credentials). Any website could make a visitor's browser post to the API: **fixed** (Origin allow-list + `Sec-Fetch-Site` check, 403 otherwise). Identity checks only accept encrypted references from a real scan, so the endpoint can't be used to look up arbitrary people. |
| **A02 Cryptographic Failures** | TLS, key handling, token signing | No TLS: **fixed** (section 1). Key separation: **fixed** (section 2). HMAC comparison already constant-time (`hmac.compare_digest`). |
| **A03 Injection** | XSS, XML (XXE), SQL, command, prompt injection | No SQL or shell commands built from input. React escapes all output, and the code never uses `dangerouslySetInnerHTML` or `eval`. A strict CSP (`script-src 'self'`, `object-src 'none'`, `base-uri 'none'`) is now sent, so injected scripts would not run. Links found in documents are shown defanged (`hxxp://evil[.]com`) and are never clickable. `.docx` XML is parsed with entity resolution off (no XXE). Prompt injection: already defended in depth (see README). |
| **A04 Insecure Design** | Abuse limits, decision path | AI never decides the verdict; consent is required per scan. The rate limiter's memory could grow without bound with spoofed clients: **fixed** (pruned above 10,000 clients). |
| **A05 Security Misconfiguration** | Headers, docs, errors, Host header | Missing headers: **fixed** (CSP, X-Frame-Options, Permissions-Policy, COOP, CORP, HSTS; `Server` header removed). Swagger `/docs` and `/openapi.json` public: **fixed** (off in production). Spoofed `Host` headers / DNS rebinding: **fixed** (`TrustedHostMiddleware`). Unexpected errors could reach the client: **fixed** (generic JSON message; internals logged by type only). Source maps off in production builds. |
| **A06 Vulnerable Components** | `pip-audit`, `npm audit` | **No known vulnerabilities** in Python or npm packages (2026-10-28). `torch` (CPU wheel) can't be audited from PyPI. Exact audited versions pinned in `backend/requirements.lock.txt`. Run both audits before each release. |
| **A07 Identification & Authentication Failures** | Auth | The app has no login, by design. **Before putting it on the public internet with real customer IDs, add authentication** (for example Entra ID / Google SSO, or Caddy `forward_auth`) so only staff can scan documents and run Home Affairs checks. This is the largest remaining risk. |
| **A08 Software & Data Integrity Failures** | Tampering with results, supply chain | Scan context is HMAC-signed, so it can't be edited before `/api/explain`. `package-lock.json` is committed and `npm ci` is used. Google Fonts CSS can't carry an integrity hash; self-hosting the fonts would remove that third party (and stop sending visitor IPs to Google). |
| **A09 Logging & Monitoring Failures** | Security events | **Fixed**: cross-origin attempts, HTTP refusals, rate-limit hits and invalid signatures are now logged as warnings, without personal data. In production, ship logs to a central store and alert on spikes. |
| **A10 Server-Side Request Forgery** | Links found in documents; the new "Paste a download link" feature | Links found *inside* documents are never fetched. Pasted download links are fetched only when the user asks, through `app/safe_fetch.py`: https and port 443 only; no `user@` addresses or internal names; every DNS answer must be a public address (private, loopback, link-local, CGNAT, metadata `169.254.169.254`, and IPv6 forms that wrap them are refused); the connection goes to the exact address that was checked (no DNS rebinding); at most 3 redirects, each re-checked; certificates verified; no cookies, credentials or proxies; 10MB / 15s caps; compressed responses refused. Tested live against `localtest.me`, bad-certificate sites and redirect loops, plus 30+ unit tests. |

### Denial of service (file parsing)

| Vulnerability found | Status |
| --- | --- |
| Request bodies were read fully before the size check (a 2GB upload would be buffered) | **Fixed**: ASGI middleware rejects by `Content-Length` and stops streamed bodies at the limit (10MB uploads, 64KB JSON) |
| A PDF with a huge page size would render to a multi-gigabyte image | **Fixed**: page render size capped at 40 megapixels |
| Corrupt `.docx` files raised unhandled errors (500) | **Fixed**: returned as 415 "damaged or not supported" |
| Image decompression bombs, zip bombs, page count | Already safe: 40MP Pillow limit, 60MB / 2000-entry `.docx` limits, 10-page PDF limit |
| Slow clients holding connections (Slowloris) | Production: Caddy header/body timeouts in `deploy/Caddyfile` |

## 4. Scanning documents sent as download links

Stage 1 checks the address without contacting its website. Stage 2 runs only when the user asks: the server
downloads the file into memory and never opens or runs it. Programs, archives and old Office files are reported,
not unpacked. A page asking for a password on a site that isn't the real provider is reported as phishing (RED).
The download comes from the server's IP address, with an honest `VeriGuard-LinkCheck` user agent.
In production, consider routing these downloads through a separate egress proxy or a network with no access to
internal systems, as a second layer under the SSRF checks.

## Hosting on Render

Render terminates TLS in front of the container, so the container listens on plain HTTP inside Render's private
network. It runs with `--proxy-headers --forwarded-allow-ips='*'`, which is safe only because the container isn't
reachable except through Render's proxy. Don't use that flag on a host where the port is exposed directly.

Caveat: behind a proxy, the rate limiter keys on the client address from `X-Forwarded-For`, and a client can add
its own entries to that header. For strict abuse limits, add rate limiting at the edge (for example Cloudflare in
front of a custom domain).

## 5. Production checklist

1. Deploy on Render with `render.yaml` (see README), or behind Caddy with `deploy/Caddyfile` on your own server.
2. Run the API on `127.0.0.1` only, with `DOCSHIELD_ENV=production`, `--proxy-headers --forwarded-allow-ips 127.0.0.1`.
3. Set `DOCSHIELD_SECRET` (48+ random chars), `DOCSHIELD_ALLOWED_ORIGINS` and `DOCSHIELD_ALLOWED_HOSTS` to the real domain.
4. Keep secrets in the host's secret store or environment, not in a file in the repo folder.
5. Add authentication (A07) before real customer data goes through it.
6. Add a CAA DNS record and submit the domain to the HSTS preload list.
7. Firewall: only ports 80/443 open; 8000/8443 never reachable from outside.
8. Run `pip-audit` and `npm audit` before each release.
