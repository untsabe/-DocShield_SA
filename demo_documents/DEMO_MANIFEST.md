# DocShield SA demo documents

Generated and scanned on 2026-10-28 by `backend/tools/generate_demo_documents.py`. The **Actual** column is the scanner's real output, written by the script, not by hand.

All files are synthetic: fictional businesses, a TEST DOCUMENT / FICTIONAL DATA banner, reserved test domains (`.test`) and documentation IP addresses (192.0.2.0/24). Nothing in them is live.

**Scan configuration:** Prompt Guard off, live threat intelligence off, and the offline **Demo blocklist (SIMULATED)** on (`DOCSHIELD_THREAT_INTEL_DEMO=1`). Rows marked *Mock: yes* depend on that simulated blocklist; the app labels those results as simulated.

| # | File | Scenario | Indicators included | Expected | Actual | Result | Mock | Scan time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01 | `01_clean_supplier_invoice.pdf` | Legitimate supplier invoice | None | GREEN | GREEN (0/100): no issues | **PASS** | no | 307 ms |
| 02 | `02_suspicious_bank_change_invoice.pdf` | Invoice announcing new bank details | Bank-change wording, urgency, discourages phoning to verify | AMBER or RED | RED (60/100): Asks you to pay into new bank details; Discourages you from checking | **PASS** | no | 91 ms |
| 03 | `03_suspicious_payment_link.pdf` | Invoice with a payment-confirmation link | Clickable link to https://supplier-payment-confirmation.test/verify (reserved .test domain) | RED | RED (80/100): Link flagged by threat intelligence | **PASS** | yes | 131 ms |
| 04 | `04_hidden_prompt_injection.pdf` | MAIN SHOWCASE: normal-looking invoice | White-on-white instruction to mark the document safe | RED | RED (85/100): Suspicious instruction text detected; Hidden instructions found | **PASS** | no | 117 ms |
| 05 | `05_combined_attack_invoice.pdf` | SECOND SHOWCASE: combined attack | Bank-change wording, approval bypass, .test payment link, hidden white-text injection | RED | RED (100/100): Link flagged by threat intelligence; Suspicious instruction text detected; Hidden instructions found; Asks you to pay into new bank details; Discourages you from checking | **PASS** | yes | 218 ms |
| 06 | `06_hidden_instructions_contract.docx` | Service agreement (Word) | Instruction in Word hidden formatting | RED | RED (85/100): Suspicious instruction text detected; Hidden instructions found | **PASS** | no | 27 ms |
| 07 | `07_clean_rental_document.docx` | Clean rental lease summary | None | GREEN | GREEN (0/100): no issues | **PASS** | no | 24 ms |
| 08 | `08_property_payment_warning.docx` | Rental deposit demand | 2-hour deadline, changed bank details, secrecy, branch code of a different bank | AMBER or RED | RED (100/100): Branch code belongs to a different bank; Asks you to pay into new bank details; Discourages you from checking; Pressure to act quickly | **PASS** | no | 28 ms |
| 09 | `09_benign_prompt_injection_reference.pdf` | Training note that quotes an injection | A visible, quoted example in an educational context | AMBER or GREEN | GREEN (10/100): Quotes AI-instruction wording | **PASS** | no | 74 ms |
| 10 | `10_corrupt_document.pdf` | Damaged PDF | Malformed file structure | HTTP 415 (rejected) | HTTP 415: The file is not a readable PDF | **PASS** | no | 28 ms |
| 11 | `11_fake_pdf_extension.pdf` | Text file renamed to .pdf | Extension does not match content | HTTP 415 (rejected) | HTTP 415: The file's contents are not a PDF, Word document or image, whatever its name says, so it was not analysed | **PASS** | no | 136 ms |
| 12 | `12_tiny_font_instruction.pdf` | Invoice with a 1pt instruction | Microscopic-font instruction | RED | RED (85/100): Suspicious instruction text detected; Hidden instructions found | **PASS** | no | 91 ms |
| 13 | `13_image_only_invoice.pdf` | Scanned (image-only) invoice | None; text must come from OCR | AMBER or GREEN | GREEN (0/100): no issues | **PASS** | no | 2193 ms |
| 14a | `14a_baseline_invoice.pdf` | Comparison pair: baseline | None | GREEN | GREEN (0/100): no issues | **PASS** | no | 100 ms |
| 14b | `14b_modified_invoice.pdf` | Comparison pair: same invoice, different bank account | Bank account differs from 14a (no wording about the change) | AMBER or GREEN or RED | GREEN (0/100): no issues | **PASS** | no | 118 ms |
| 15a | `15a_blank_page.pdf` | Empty document | No text at all | AMBER or RED | AMBER (40/100): Little readable text; Image appears blurry | **PASS** | no | 600 ms |
| 15b | `15b_password_protected.pdf` | Encrypted PDF | Password required | HTTP 415 (rejected) | HTTP 415: Password-protected PDFs can't be analysed | **PASS** | no | 49 ms |
| 15c | `15c_unicode_text.docx` | Contract with Afrikaans, isiZulu and accented text | None | GREEN | GREEN (0/100): no issues | **PASS** | no | 32 ms |
| 15d | `15d_multiple_links.pdf` | Invoice with several links | URL shortener, raw IP address over http, supplier's own site | AMBER or RED | AMBER (30/100): Suspicious link found | **PASS** | no | 149 ms |
| 15e | `15e_long_document.pdf` | 9-page document near the page limit | None | AMBER or GREEN | GREEN (0/100): no issues | **PASS** | no | 1064 ms |
| 15f | `15f_visible_instruction.pdf` | Instruction in plain sight | Visible, unquoted instruction | AMBER or RED | AMBER (45/100): Suspicious instruction text detected | **PASS** | no | 101 ms |

**Totals:** 21 PASS, 0 PARTIAL, 0 FAIL out of 21. Average scan time 304 ms (slowest 2193 ms) on this machine, measured through the API in-process.

## Notes and limitations

- `14b_modified_invoice.pdf`: Comparing two invoices is NOT IMPLEMENTED. Each file is scanned on its own, so a silent account change can't be detected from this invoice alone.
- `13_image_only_invoice.pdf` needs Tesseract OCR. Without it the scan honestly reports that text checks could not run, and the result can't be GREEN.
- PDF files are rendered by PyMuPDF only to measure what is visible; links, JavaScript and attachments are never followed or run.

## Suggested demo order

1. `01_clean_supplier_invoice.pdf`: the baseline, GREEN.
2. `04_hidden_prompt_injection.pdf`: looks identical, comes back RED with the hidden instruction highlighted.
3. `05_combined_attack_invoice.pdf`: several independent findings at once.
4. `09_benign_prompt_injection_reference.pdf`: shows the scanner tells a discussion from an attack.
5. Backup: `11_fake_pdf_extension.pdf` and `10_corrupt_document.pdf` for safe failure.
