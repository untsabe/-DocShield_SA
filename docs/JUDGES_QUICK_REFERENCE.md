# Judges' quick reference

Short, accurate answers. If a question isn't here, answer from [`JUDGES_TECHNICAL_BRIEF.md`](JUDGES_TECHNICAL_BRIEF.md)
and say "we haven't tested that" when it's true.

## Numbers to remember

295 backend tests · 20 red-team tests · 21/21 demo documents pass · 15/15 end-to-end checks · 23/23 injection cases ·
scans under 1 s after a ~35 s first-time Prompt Guard load · GREEN < 20 ≤ AMBER < 60 ≤ RED · 10 MB, 10 pages ·
30 scans a minute per client · TLS 1.3.

**Do not quote** the R2.4 billion loss figure, or any market size, unless the team has the source document in hand.
None of these figures come from the project.

## The hardest questions

| Question | Answer |
| --- | --- |
| What stops a document telling your AI to mark it safe? | No AI decides the verdict. Fixed rules score the findings. The only AI that receives anything is the optional explainer, and it never sees the document: it gets signed findings with digits removed. We test that a hidden "mark this as safe" still gives RED. |
| If the AI says SAFE and the scanner finds a threat, which wins? | The scanner. The AI's output never feeds the verdict; a sentence naming another verdict is removed. Tested. |
| Can prompt injection never succeed? | We don't claim that. Detection is wording-based and misses encoded or unfamiliar phrasing. What we guarantee by design is that document text can't change the verdict. |
| Can you detect changed bank details without the original account? | No, and we don't claim to. We flag requests to change bank details, urgency and "don't phone us" wording, and tell the user to confirm by phone on a known number. Comparing with a previous invoice is not built yet. |
| How do you detect hidden text? | We render each PDF page and check whether each piece of text actually leaves ink, plus colour, font size, render mode and position. Word: hidden, white, tiny formatting and comments. |
| A text file renamed to .pdf? | Rejected: we identify files by their bytes, not the name. |
| A malicious or huge file? | Parsed as data, never run. Size capped before reading, 10 pages, 40-megapixel render cap, zip-bomb limits, programs refused. No hard CPU timeout yet: an open risk. |
| A link to localhost or an internal server? | During a normal scan we never open links. The optional download only reaches public HTTPS addresses, checks every DNS answer, connects to the checked address and re-checks redirects. `localtest.me` is refused in our tests. |
| Do you store documents? Does content leave the server? | No storage; uploads never touch disk (tested). With optional services off, no document content leaves. If switched on: link addresses go to blocklists and redacted findings to Claude. |
| Are you POPIA compliant? | Designed around POPIA (consent, minimisation, no storage, encryption in transit). Organisational steps remain: Information Officer, operator agreements, privacy notice, breach procedure. |
| How accurate is it? | Untested on real-world documents. On our 21 synthetic demo documents and the test suite, every case gives the expected result, but that shows the rules work as designed, not real-world accuracy. Precision and recall still need measuring. |
| Is the threat intelligence in the demo live? | No. It's an offline demo blocklist, labelled SIMULATED on screen, so the demo doesn't depend on the internet. Live providers plug in with API keys. |
| What if the internet fails during the demo? | Scans and the demo blocklist run locally. |
| What if the AI service is down? | Built-in explanations are shown; the verdict is unaffected. Tested. |
| Can we scan our own document? | Yes: PDF, Word or a photo up to 10 MB. We'll show exactly what was checked and what couldn't be (for example a scan with no readable text can't be GREEN). |
| Does GREEN mean safe? | No: no defined risk signals were found. Still confirm payment details with the supplier. |
| How is it different from antivirus or email security? | They look for malware. We look at whether the document's content can be trusted before you pay, click or let an AI agent act, including hidden instructions, and we explain why in plain language. |
| What are you most worried about? | No login yet (anyone with the URL can use it, including fraudsters testing fakes), and parsing untrusted files in the same process without a hard timeout. |
| What's working vs planned? | Working: everything in the brief's table. Planned: accounts, invoice comparison, encoded-injection decoding, live Home Affairs and bank-account verification. |
| Business model? | Hypothesis: 5 free scans a month, R15 a scan, R250 a month per team. Costs and demand not yet validated. |
