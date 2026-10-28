# DocShield SA: technical brief for judges

*Check Before You Click. Verify Before You Pay.* HackSecure 2026. Facts as of 2026-10-28; every capability marked
"working" below has automated tests (see [`TEST_RESULTS.md`](TEST_RESULTS.md)).

## The problem

South African businesses receive invoices, supplier letters, contracts and rental documents that can carry phishing
links, changed bank details, hidden text and instructions aimed at AI tools (prompt injection). People can't see
hidden text, and AI assistants that read documents can be steered by it. DocShield SA checks a document before
anyone clicks a link, trusts its contents or pays.

**Customers:** SMMEs and their finance staff, accountants, landlords and property agencies, and companies whose AI
agents process documents (through the API).

## What works today

| Area | What DocShield SA does |
| --- | --- |
| Files | PDF, Word (.docx), JPG/PNG/WEBP/HEIC photos and scans; up to 10 MB and 10 pages; identified by content, not name |
| Links | Extracted from PDF link annotations, Word hyperlinks and plain text. Flags look-alike and impersonating domains (SA banks, SARS, Microsoft, DocuSign), link text that hides the real address, shorteners, raw IPs, risky schemes and endings. Live blocklists when API keys are set; an offline, clearly labelled SIMULATED blocklist for demos |
| Hidden content | PDF: white-on-white, invisible render mode, microscopic fonts, text covered by shapes, off-page text, comments. Word: hidden formatting, white, tiny, comments. Photos: faint text. PDF pages are rendered to check whether text really leaves ink |
| Prompt injection | Rule-based detection of instruction overrides, messages addressed to AI, role text, "mark as safe" orders; optional Meta Prompt Guard 2 classifier. Quoted, educational mentions are told apart from attacks |
| Payment fraud | Bank-change requests, urgency, secrecy and approval-bypass wording, crypto and gift-card payment, invoice totals and VAT, branch code vs bank, look-alike email domains |
| Dangerous content | Macros, PDF JavaScript and launch actions, remote templates, embedded objects, programs disguised as documents |
| Personal documents | SA ID checksum and dates, payslip arithmetic, bank-statement running balance, photo-editing traces |
| Documents sent as links | Checks the address without opening it; on request, downloads it safely on the server and scans it |
| Results | GREEN / AMBER / RED, a 0 to 100 score, every finding with a plain-language reason, hidden text highlighted on the page, recommended next steps, printable report |
| Explanations | Free built-in explanations; Claude optional |

**Not built:** user accounts, comparing an invoice with a previous one, decoding Base64 or other encoded injections,
non-English injection rules, a live Home Affairs check (demo only), live verification of bank-account ownership.

## How a verdict is produced

Each detector adds points: under 20 is GREEN, 20 to 59 AMBER, 60 or more RED, and a critical finding (macros, a
fake sign-in page, a broken running balance on a clearly read statement) is RED by itself. No AI model decides the
verdict. If text can't be read, the result can't be GREEN; a failed scan returns an error message and no verdict.
GREEN means "no defined risk signals found", not "genuine".

## AI: what is and isn't used

| AI | Role | Can it change the verdict? |
| --- | --- | --- |
| Prompt Guard 2 (Meta, 22M parameters, runs locally) | One detection signal for injections | It adds points like any rule; it can't remove findings |
| Claude (optional) | Explains a finished result in plain language | No. It never sees the document, only signed findings with digits removed; its answer is filtered and the verdict never comes from it |

## Data handling

Documents are processed in memory and never written to disk, not even as temporary files (tested). Nothing is stored
on the server. What can leave the server, only when switched on or requested: link addresses to blocklists (query
strings removed), redacted findings to Claude, a download request to a pasted link's website. Details:
[`PRIVACY_AND_POPIA_READINESS.md`](PRIVACY_AND_POPIA_READINESS.md).

## Security of the application

HTTPS end to end in development and from the browser in production (TLS 1.3 negotiated, HSTS, plain HTTP refused,
forged certificates refused). OWASP Top 10 review with 17 fixes, each tested: cross-site request blocking, Host
checks, security headers, request size limits, PDF and zip-bomb limits, SSRF-hardened downloads, signed AI context,
per-purpose keys. Audit: [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md).

## Evidence

- 295 backend tests pass, including 20 red-team tests built from the judges' question bank.
- 21 synthetic demo documents scanned through the API: 21 PASS ([`DEMO_MANIFEST.md`](../demo_documents/DEMO_MANIFEST.md)).
- 15 end-to-end checks pass through the running HTTPS website.
- 23 prompt-injection cases pass ([`PROMPT_INJECTION_TEST_REPORT.md`](PROMPT_INJECTION_TEST_REPORT.md)).
- These are synthetic test sets. They show the rules work as designed; they are **not** an accuracy measurement on
  real-world documents. Precision, recall and false-positive rates have not been measured.

## Known limitations

- No login: anyone with the URL can use it (and a fraudster could test fake documents against it).
- A single invoice can't prove an account belongs to the supplier; DocShield flags change requests and tells the
  user to verify by phone.
- Rule-based detection misses wording it doesn't know; new phishing domains not yet on a blocklist rely on the
  look-alike heuristics.
- Parsers run in the API process with size limits but no hard CPU timeout.

## Differentiators

- Checks the document itself and the business decision that follows (pay, click, hand to an AI agent), not just
  malware.
- Can't be talked out of a verdict: rules decide; AI only explains.
- Shows *where* the hidden text is on the page, in plain language for non-technical staff.
- Built for South Africa: SA banks, SARS, branch codes, ID numbers, POPIA-minded data handling.

## Proposed business model (hypotheses, not validated)

Five free scans a month, R15 per additional scan, R250 a month team subscription with fair-use limits. Processing
cost per scan is mainly compute: scans run locally in under a second after warm-up, with no paid API needed unless
Claude or VirusTotal are switched on. Costs and demand still need to be measured.

## Next

Accounts and API keys, a document-comparison feature for supplier bank details, encoded-injection decoding,
a sandboxed parser worker, live Home Affairs and bank-account verification partners, and an accuracy study on
real (consented, anonymised) documents.
