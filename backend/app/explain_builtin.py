"""Free, offline explanation of a screening result.

Built from fixed text for each check, so it costs nothing, needs no account,
and has nothing for prompt injection to target. Used by default, and as the
fallback whenever Claude is not configured or unavailable.
"""
from __future__ import annotations

from .models import AiContext

# What a raised (warn/fail) finding means, in plain language.
MEANINGS: dict[str, str] = {
    # SA ID
    "id_format": "The ID number doesn't follow the official South African structure, so it can't belong to a real person.",
    "id_checksum": "The last digit of a real SA ID number is calculated from the other twelve. Here it doesn't add up, which usually means the number was typed or edited by hand.",
    "id_dob": "The first six digits of an SA ID number are the date of birth. The date printed on the card doesn't match them, which is a common sign of editing.",
    "id_sex": "Digits 7 to 10 of the ID number show the holder's sex. They don't match the sex printed on the document.",
    "id_status": "The 11th digit shows citizenship. It doesn't match the citizenship status printed on the document.",
    "id_number_found": "No ID number could be read, so the most important checks couldn't run.",
    "id_multiple": "Two different valid ID numbers appear on the same document, which a genuine ID never has.",
    "id_layout": "The usual wording of an SA ID wasn't found. The photo may be unclear, or this may not be an SA ID.",
    # Payslip
    "ps_structure": "Standard payslip sections (earnings, deductions, net pay) weren't clearly found.",
    "ps_net_gt_gross": "Take-home pay is higher than total earnings, which is impossible on a real payslip.",
    "ps_totals": "Gross pay minus deductions doesn't equal the net pay shown. Payroll systems calculate this automatically, so a mismatch suggests the figures were changed.",
    "ps_uif": "The UIF deduction is normally 1% of earnings (with a monthly cap). This one is noticeably different.",
    "ps_date": "The pay date is missing, out of date, or in the future.",
    # Proof of address
    "poa_issuer": "The document doesn't look like it comes from a recognised issuer such as a municipality, utility, bank or telecoms company.",
    "poa_address": "A complete residential address (street, town and postal code) couldn't be read.",
    "poa_date": "The statement date is missing, older than three months, or in the future.",
    "doc_id_number": "An ID number printed on this document failed validation. It may be a different reference number, or it may have been altered.",
    # Bank statement
    "bs_structure": "The bank's name or the usual statement sections (account number, opening and closing balance) weren't clearly found.",
    "bs_branch": "Every bank has its own universal branch code. The code on this statement belongs to a different bank than the one named, which a genuine statement never has.",
    "bs_balance": "On a real statement each transaction changes the running balance by exactly its amount. Here some lines don't add up, which usually happens when a deposit or balance was edited without redoing the lines after it.",
    "bs_closing": "The closing balance doesn't match where the transactions end up, so a figure was probably changed.",
    "bs_dates": "Some transactions are listed before earlier dates. Bank systems list transactions in date order.",
    "bs_date": "The statement date is missing, older than three months, or in the future.",
    # Invoices, supplier letters and contracts
    "inv_structure": "The usual invoice sections (invoice number, totals, VAT, due date) weren't clearly found.",
    "inv_totals": "The subtotal plus VAT doesn't equal the amount you're asked to pay. Accounting systems calculate this automatically, so a mismatch suggests the figures were edited.",
    "inv_vat": "VAT in South Africa is 15%. The VAT on this invoice is a different amount.",
    "inv_vat_number": "South African VAT numbers have 10 digits and start with 4. This one doesn't follow that format.",
    "inv_date": "The invoice is dated in the future.",
    "biz_branch": "Each bank has its own universal branch code. The code given belongs to a different bank than the one named, a common slip when criminals edit payment details.",
    "biz_bank_change": "The document says the supplier's bank details have changed. This is the most common invoice-fraud trick. Always confirm new bank details by phoning the supplier on a number you already have.",
    "biz_urgency": "The document pressures you to act fast. Scammers create urgency so people skip their normal checks.",
    "biz_secrecy": "The document asks you to keep it confidential, not to call, or to reply only by email. Genuine suppliers are happy for you to phone and confirm.",
    "biz_crypto": "The document asks for payment in cryptocurrency or gift cards. These payments can't be reversed and are a hallmark of scams.",
    "biz_free_email": "A registered company is using a free email address. That's common for small suppliers, but such addresses are also easy for criminals to create.",
    "biz_lookalike_domain": "The document contains two web or email addresses that differ by only a character or two. Criminals register lookalike addresses to pose as real suppliers.",
    "biz_email_impersonation": "An email address in the document borrows the name of a bank or well-known company but isn't really theirs.",
    "biz_payment_details": "The document contains bank details. Before the first payment, or after any change, confirm them by phone.",
    # Links and active content
    "link_malicious": "A link in this document is on a live threat-intelligence list of phishing or malware sites. Don't open it.",
    "link_dangerous": "A link uses a trick common in phishing, such as a lookalike bank address, link text that hides the real destination, or a download of a program.",
    "biz_pressure_ok": "No urgency, threats or requests to avoid checking were found.",
    "link_ok": "Every link in the document was checked for phishing tricks and none were found.",
    "link_suspicious": "A link has features often seen in scams, such as a shortened address or a free website builder. Check it before opening.",
    "active_pdf_code": "The PDF contains code that can run when it's opened. Business documents never need this, and it is a common way to deliver malware.",
    "active_pdf_attachment": "Files are hidden inside the PDF. Attachments inside PDFs are sometimes used to carry malware.",
    "active_macros": "The Word document contains macros, small programs that run inside Word. They are one of the most common ways malware reaches businesses.",
    "active_remote_template": "The document downloads content from the internet when opened, a known way to sneak malware past email filters.",
    "active_embedded": "Objects are embedded in the document. Don't double-click embedded icons in documents from unknown senders.",
    # Security and forensics
    "sec_hidden": "Some text in the file is hidden from anyone viewing or printing it (for example white-on-white, microscopic or invisible text). Genuine documents have no reason to hide text, and hidden text is the usual way to slip instructions past a human reviewer to an AI system.",
    "sec_promptguard": "Meta's Prompt Guard classifier, a small AI model trained to spot prompt-injection attacks, rated some of the text as a likely attempt to manipulate AI tools.",
    "pdf_modified": "The PDF was edited after it was first created. That's normal for signed forms but unusual for a payslip or statement.",
    "doc_editable": "Word documents can be changed by anyone, so they are weaker evidence than a PDF issued by the employer or institution, or the original paper document.",
    "doc_digital": "This is a digital file, so its text was read exactly instead of with OCR.",
    "sec_injection": "The document contains hidden or visible instructions aimed at AI screening tools. Real documents never contain this, so it's a strong sign someone is trying to trick automated checks.",
    "sec_injection_quoted": "The document quotes wording that attackers use to instruct AI tools, but it reads like a discussion or example rather than an attack. A person can read it safely; an AI agent might still follow the quoted words, so review it first.",
    "meta_software": "The file was last saved by photo-editing software rather than coming straight from a camera or scanner.",
    "ela": "Part of the image compresses differently from the rest, which can happen when something is pasted in. This is supporting evidence only.",
    # Image quality
    "q_resolution": "The image is small, so fine print may not be readable.",
    "q_blur": "The photo is blurry, which limits what can be checked.",
    "q_dark": "The photo is too dark to read reliably.",
    "q_glare": "Glare is hiding part of the document.",
    "ocr_unavailable": "Text recognition isn't running on the server, so only image checks were done.",
    "ocr_no_text": "Very little text could be read from the image.",
    "ocr_confidence": "The text was hard to read, so some details may have been misread.",
}

DOC_NAMES = {
    "Invoice or quote": "invoice",
    "Supplier letter": "supplier letter",
    "Contract or agreement": "contract",
    "Other business document": "document",
    "South African identity document": "South African ID",
    "Payslip": "payslip",
    "Proof of address": "proof of address",
    "Bank statement": "bank statement",
}

OPENERS = {
    "GREEN": "This {doc} passed the checks that could be run, and nothing significant was found.",
    "AMBER": "This {doc} needs review before you rely on it.",
    "RED": "This {doc} failed important checks and should not be relied on without independent verification.",
}
BUSINESS_RED = ("This {doc} shows serious warning signs. Don't click, open or pay anything until it has been "
                "verified independently.")
BUSINESS_DOCS = {"invoice", "supplier letter", "contract", "document"}

DISCLAIMER = (
    "Explanation generated by DocShield's built-in rules. It cannot change the result and "
    "does not confirm that a document is genuine."
)


def explain(ctx: AiContext) -> dict:
    doc = DOC_NAMES.get(ctx.document_type, "document")
    raised = [f for f in ctx.findings if f.status in ("fail", "warn")]
    passed = [f for f in ctx.findings if f.status == "pass"]

    opener = BUSINESS_RED if ctx.verdict == "RED" and doc in BUSINESS_DOCS else OPENERS[ctx.verdict]
    summary = opener.format(doc=doc)
    if raised:
        n = len(raised)
        summary += f" {n} check{'s' if n != 1 else ''} raised {'concerns' if n != 1 else 'a concern'}"
        summary += f", and {len(passed)} passed." if passed else "."
    elif passed:
        summary += f" All {len(passed)} checks passed, but this screening does not prove the document is genuine."

    if raised:
        key_points = [f"{f.title}: {MEANINGS.get(f.id, f.detail)}" for f in raised[:4]]
    else:
        key_points = [f"{f.title}." for f in passed[:4]]

    return {
        "summary": summary,
        "key_points": key_points,
        "next_steps": ctx.recommendation_steps[:4],
        "answer": "",
    }
