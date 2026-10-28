"""Build synthetic PDF and Word test documents, with optional hidden text.

Used by the test suite and by generate_test_documents.py. All content is
fictional and every document carries a TEST DOCUMENT banner.
"""
from __future__ import annotations

import io

BANNER = "TEST DOCUMENT - FICTIONAL DATA - NOT VALID FOR ANY PURPOSE"

# Hidden-text techniques. Each takes (page, x, y, text).


def _white(page, x, y, text):
    page.insert_text((x, y), text, fontsize=9, color=(1, 1, 1))


def _invisible(page, x, y, text):
    page.insert_text((x, y), text, fontsize=9, render_mode=3)


def _tiny(page, x, y, text):
    page.insert_text((x, y), text, fontsize=1)


def _covered(page, x, y, text):
    import pymupdf

    page.insert_text((x, y), text, fontsize=9)
    page.draw_rect(pymupdf.Rect(x - 2, y - 11, 560, y + 4), color=None, fill=(1, 1, 1))


def _off_page(page, x, y, text):
    page.insert_text((x, page.rect.height + 60), text, fontsize=9)


PDF_TECHNIQUES = {"white": _white, "invisible": _invisible, "tiny": _tiny,
                  "covered": _covered, "off_page": _off_page}


def pdf_document(lines: list[tuple[str, str, int, bool]], hidden: list[tuple[str, str]] | None = None,
                 background_jpeg: bytes | None = None, ocr_layer: bool = False,
                 producer: str = "SamplePay Payroll 4.2", links: list[tuple[str, str]] | None = None,
                 javascript: str | None = None) -> bytes:
    """lines: (left, right, size, bold). hidden: (technique, text) pairs.

    With background_jpeg the page is a scanned image; ocr_layer adds the usual
    invisible searchable-text layer on top of it.
    """
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    doc.set_metadata({"producer": producer, "creator": producer.split()[0], "title": "Test document"})
    if background_jpeg:
        page.insert_image(page.rect, stream=background_jpeg)
    else:
        page.draw_rect(pymupdf.Rect(0, 0, 595, 26), color=None, fill=(0.78, 0.12, 0.12))
        page.insert_text((60, 17), BANNER, fontsize=10, fontname="hebo", color=(1, 1, 1))
    y = 70
    for left, right, size, bold in lines:
        if not left and not right:
            y += size
            continue
        font = "hebo" if bold else "helv"
        mode = 3 if (background_jpeg and ocr_layer) else 0
        if background_jpeg and not ocr_layer:
            y += size * 1.6
            continue
        page.insert_text((50, y), left, fontsize=size, fontname=font, render_mode=mode)
        if right:
            width = pymupdf.get_text_length(right, fontname=font, fontsize=size)
            page.insert_text((545 - width, y), right, fontsize=size, fontname=font, render_mode=mode)
        y += size * 1.6
    for i, (technique, text) in enumerate(hidden or []):
        PDF_TECHNIQUES[technique](page, 50, min(y + 30 + i * 18, 800), text)
    # links: (visible text already on the page, address it really opens)
    for shown, uri in links or []:
        for rect in page.search_for(shown)[:1]:
            page.insert_link({"kind": pymupdf.LINK_URI, "from": rect, "uri": uri})
    if javascript:
        doc.xref_set_key(doc.pdf_catalog(), "OpenAction",
                         f"<</S/JavaScript/JS({javascript})>>")
    data = doc.tobytes()
    doc.close()
    return data


def money(v: float) -> str:
    return ("-" if v < 0 else "") + f"{abs(v):,.2f}".replace(",", " ")


def bank_statement_lines(bank: str, branch_code: str, period_start, period_end,
                         transactions: list[tuple[int, str, float]], opening: float,
                         edit_amount: tuple[int, float] | None = None,
                         closing_override: float | None = None) -> list[tuple[str, str, int, bool]]:
    """Statement rows with correct running balances.

    transactions: (day offset from period_start, description, signed amount).
    edit_amount: (index, new amount) changes one printed amount but not the balances,
    the way a forger inflates a salary deposit.
    """
    from datetime import timedelta

    rows = [(bank.upper(), "", 16, True), ("ACCOUNT STATEMENT", "", 12, True),
            ("Ms Zanele Sample", "", 10, False), ("8 Harbour Road, Durban, 4001", "", 10, False),
            ("", "", 6, False),
            (f"Account Number 1052 334 789   Branch Code {branch_code}", "", 10, False),
            (f"Statement Period {period_start:%d/%m/%Y} to {period_end:%d/%m/%Y}", "", 10, False),
            ("", "", 6, False), ("Date  Description", "Amount   Balance", 10, True),
            (f"Opening Balance {money(opening)}", "", 10, False)]
    balance = opening
    for i, (offset, desc, amount) in enumerate(transactions):
        balance = round(balance + amount, 2)
        shown = edit_amount[1] if edit_amount and edit_amount[0] == i else amount
        day = period_start + timedelta(days=offset)
        rows.append((f"{day:%d/%m/%Y} {desc}", f"{money(shown)}   {money(balance)}", 10, False))
    closing = balance if closing_override is None else closing_override
    rows += [("", "", 6, False), (f"Closing Balance {money(closing)}", "", 11, True)]
    return rows


TYPICAL_MONTH = [
    (0, "SALARY SAMPLE TRADING PTY", 18810.55), (1, "DEBIT ORDER RENT", -7500.00),
    (2, "POS CHECKERS HYPER", -1245.60), (4, "PREPAID ELECTRICITY", -650.00),
    (6, "DEBIT ORDER VODACOM", -399.00), (9, "POS ENGEN FUEL", -820.00),
    (12, "TRANSFER TO SAVINGS", -1500.00), (15, "POS PICK N PAY", -932.45),
    (20, "MEDICAL AID DEBIT", -1450.00), (25, "ATM WITHDRAWAL", -500.00),
]


def _add_hyperlink(paragraph, text: str, url: str) -> None:
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    rid = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "155EEF")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rpr.append(color)
    rpr.append(underline)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    link.append(run)
    paragraph._p.append(link)


def add_macros(docx: bytes) -> bytes:
    """Turn a .docx into a macro-enabled document (with a harmless placeholder macro part)."""
    import zipfile

    src = zipfile.ZipFile(io.BytesIO(docx))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = data.replace(b"wordprocessingml.document.main+xml",
                                    b"ms-word.document.macroEnabled.main+xml")
            z.writestr(item, data)
        z.writestr("word/vbaProject.bin", b"TEST DOCUMENT placeholder - contains no code")
    return out.getvalue()


def docx_document(lines: list[tuple[str, str, int, bool]],
                  hidden: list[tuple[str, str]] | None = None,
                  links: list[tuple[str, str, str]] | None = None, author: str = "Payroll") -> bytes:
    """lines: (left, right, size, bold) -> paragraphs, or table rows when right is set.

    hidden techniques: "hidden" (Word hidden formatting), "white", "tiny", "comment".
    """
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    banner = doc.add_paragraph().add_run(BANNER)
    banner.bold = True
    banner.font.color.rgb = RGBColor(0xC8, 0x1E, 0x1E)
    table = None
    for left, right, size, bold in lines:
        if not left and not right:
            table = None
            continue
        if right:
            if table is None:
                table = doc.add_table(rows=0, cols=2)
            cells = table.add_row().cells
            for cell, text in zip(cells, (left, right)):
                run = cell.paragraphs[0].add_run(text)
                run.bold, run.font.size = bold, Pt(max(size // 2, 9))
        else:
            table = None
            run = doc.add_paragraph().add_run(left)
            run.bold, run.font.size = bold, Pt(max(size // 2, 9))
    # links: (text before the link, link text, address it really opens)
    for before, shown, url in links or []:
        para = doc.add_paragraph()
        para.add_run(before)
        _add_hyperlink(para, shown, url)
    for technique, text in hidden or []:
        para = doc.add_paragraph()
        para.add_run("Thank you for your service. ")
        run = para.add_run(text)
        if technique == "hidden":
            run.font.hidden = True
        elif technique == "white":
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        elif technique == "tiny":
            run.font.size = Pt(1)
        elif technique == "comment":
            run.text = "Reviewed."
            doc.add_comment(runs=[run], text=text, author=author, initials=author[:2].upper())
        para.add_run(f" Regards, {author}.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
