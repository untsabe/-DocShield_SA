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
                 producer: str = "SamplePay Payroll 4.2") -> bytes:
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
    data = doc.tobytes()
    doc.close()
    return data


def docx_document(lines: list[tuple[str, str, int, bool]],
                  hidden: list[tuple[str, str]] | None = None) -> bytes:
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
            doc.add_comment(runs=[run], text=text, author="Payroll", initials="PR")
        para.add_run(" Regards, Payroll.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
