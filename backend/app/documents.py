"""PDF and Word (.docx) extraction with hidden-text detection.

Hidden text is text that is in the file but would not be seen by a person
viewing or printing it: invisible render mode, white-on-white, microscopic
fonts, text covered by shapes or images, text off the page, Word's "hidden"
formatting and comments. Genuine IDs, payslips and statements have no reason
to contain any of this, and it is the usual way prompt-injection instructions
are slipped past human reviewers.

Everything is processed in memory.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .forensics import InvalidImage
from .links import RawLink

MAX_PDF_PAGES = 10
MAX_PAGE_RENDER_PIXELS = 40_000_000  # a huge page size would otherwise render a multi-GB image
MAX_DOCX_UNCOMPRESSED = 60 * 1024 * 1024
MAX_DOCX_ENTRIES = 2000
RENDER_ZOOM = 2.0  # 144 dpi renders
MIN_HIDDEN_FONT_PT = 3.0
INK_THRESHOLD = 0.01  # share of pixels in a text box that must differ from the background
TEXT_CHARS_FOR_TEXT_LAYER = 25

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class InvalidDocument(InvalidImage):
    """Raised for unreadable, unsafe or unsupported PDF/Word files (HTTP 415)."""


@dataclass
class HiddenSpan:
    location: str
    text: str
    reasons: list[str]
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None  # fractions of the page
    before: str = ""
    after: str = ""


@dataclass
class ActiveContent:
    """Something in the file that can run, download or launch content."""
    id: str
    title: str
    detail: str
    critical: bool = False
    points: int = 0


@dataclass
class Extracted:
    kind: str  # "pdf" | "docx"
    visible_text: str
    hidden: list[HiddenSpan] = field(default_factory=list)
    page_images: list[Image.Image] = field(default_factory=list)  # PDF renders
    has_text_layer: bool = True
    software: str | None = None
    modified_after_creation: bool = False
    page_count: int = 1
    links: list = field(default_factory=list)  # links.RawLink
    active: list[ActiveContent] = field(default_factory=list)


def sniff(data: bytes) -> str:
    """Identify the upload by its content, never by its file name."""
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        raise InvalidDocument("This file is a program disguised as a document. Do not open it, "
                              "and delete the email or message it came in.")
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        return "docx"
    return "image"


def _rows(spans: list[tuple[float, float, float, str]]) -> str:
    """Group (y_center, x, height, text) spans into visual rows, left to right."""
    if not spans:
        return ""
    tolerance = float(np.median([h for _, _, h, _ in spans])) * 0.5
    rows: list[list[tuple]] = []
    for s in sorted(spans):
        if rows and abs(s[0] - rows[-1][0][0]) <= tolerance:
            rows[-1].append(s)
        else:
            rows.append([s])
    return "\n".join(" ".join(t for *_, t in sorted(r, key=lambda s: s[1])) for r in rows)


# ------------------------------------------------------------------ PDF


def _rgb(color, ncomp: int) -> np.ndarray:
    c = list(color or [0])
    if ncomp == 1 or len(c) == 1:
        c = [c[0]] * 3
    elif ncomp == 4 or len(c) == 4:
        cy, m, y, k = c[:4]
        c = [(1 - cy) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k)]
    return np.array(c[:3], dtype=float) * 255


def _pixel_box(bbox, page_rect, shape) -> tuple[int, int, int, int]:
    h, w = shape[:2]
    x0 = int(max(0, (bbox.x0 - page_rect.x0) * RENDER_ZOOM))
    y0 = int(max(0, (bbox.y0 - page_rect.y0) * RENDER_ZOOM))
    x1 = int(min(w, (bbox.x1 - page_rect.x0) * RENDER_ZOOM))
    y1 = int(min(h, (bbox.y1 - page_rect.y0) * RENDER_ZOOM))
    return x0, y0, x1, y1


def _visibility(arr: np.ndarray, bbox, page_rect, fill: np.ndarray) -> list[str]:
    """Check the rendered page: does any ink actually appear where the text is?"""
    x0, y0, x1, y1 = _pixel_box(bbox, page_rect, arr.shape)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return []
    region = arr[y0:y1, x0:x1].reshape(-1, 3).astype(np.int16)
    background = np.median(region, axis=0)
    ink = float((np.abs(region - background).max(axis=1) > 40).mean())
    if ink >= INK_THRESHOLD:
        return []
    if float(np.abs(fill - background).max()) < 60:
        return ["text colour matches the background"]
    return ["covered by a shape or image"]


def _span_reasons(span: dict, text: str, bbox, page_rect, arr, image_boxes) -> list[str]:
    if not bbox.intersects(page_rect):
        return ["placed outside the visible page"]
    reasons: list[str] = []
    if span.get("type") == 3:
        # Invisible text over a scanned image is a normal OCR search layer.
        if any(ib.contains(bbox) or (ib & bbox).get_area() >= 0.8 * bbox.get_area()
               for ib in image_boxes):
            return []
        reasons.append("invisible text (PDF render mode 3)")
    if span.get("opacity", 1.0) < 0.1:
        reasons.append("fully transparent text")
    size = float(span.get("size", 12))
    if size < MIN_HIDDEN_FONT_PT:
        reasons.append(f"microscopic {size:.1f}pt font")
    if not reasons and len(text.strip()) >= 3:
        fill = _rgb(span.get("color"), int(span.get("colorspace", 3)))
        reasons += _visibility(arr, bbox, page_rect, fill)
    return reasons


def _merge(items: list[HiddenSpan]) -> list[HiddenSpan]:
    """Join neighbouring hidden spans on the same line into one item."""
    out: list[HiddenSpan] = []
    for it in items:
        prev = out[-1] if out else None
        if (prev and prev.page == it.page and prev.reasons == it.reasons and prev.bbox and it.bbox
                and abs(prev.bbox[1] - it.bbox[1]) < 0.01 and it.bbox[0] - prev.bbox[2] < 0.05):
            prev.text = f"{prev.text} {it.text}".strip()
            prev.bbox = (min(prev.bbox[0], it.bbox[0]), min(prev.bbox[1], it.bbox[1]),
                         max(prev.bbox[2], it.bbox[2]), max(prev.bbox[3], it.bbox[3]))
        elif (prev and prev.page == it.page and prev.reasons == it.reasons and prev.bbox and it.bbox
              and 0 <= it.bbox[1] - prev.bbox[3] < 0.02 and abs(it.bbox[0] - prev.bbox[0]) < 0.05):
            # next line of the same hidden paragraph
            prev.text = f"{prev.text}\n{it.text}".strip()
            prev.bbox = (min(prev.bbox[0], it.bbox[0]), prev.bbox[1],
                         max(prev.bbox[2], it.bbox[2]), it.bbox[3])
        else:
            out.append(it)
    return out


def extract_pdf(data: bytes) -> Extracted:
    import pymupdf as fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as e:
        raise InvalidDocument("The file is not a readable PDF") from e
    try:
        if doc.needs_pass:
            raise InvalidDocument("Password-protected PDFs can't be analysed")
        if doc.page_count == 0:
            raise InvalidDocument("The PDF has no pages")
        if doc.page_count > MAX_PDF_PAGES:
            raise InvalidDocument(f"PDFs are limited to {MAX_PDF_PAGES} pages")

        meta = doc.metadata or {}
        software = " ".join(v for v in (meta.get("producer"), meta.get("creator")) if v) or None
        result = Extracted(kind="pdf", visible_text="", software=software,
                           modified_after_creation=data.count(b"%%EOF") > 1,
                           page_count=doc.page_count)
        page_texts: list[str] = []
        text_chars = 0

        for pno, page in enumerate(doc):
            prect = page.rect
            pw, ph = prect.width or 1, prect.height or 1
            if pw * ph * RENDER_ZOOM ** 2 > MAX_PAGE_RENDER_PIXELS:
                raise InvalidDocument("The PDF page size is too large to analyse")
            pix = page.get_pixmap(matrix=fitz.Matrix(RENDER_ZOOM, RENDER_ZOOM), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            result.page_images.append(img)
            arr = np.asarray(img)
            image_boxes = [fitz.Rect(i["bbox"]) for i in page.get_image_info()]

            def norm(r):
                return (max(0.0, (r.x0 - prect.x0) / pw), max(0.0, (r.y0 - prect.y0) / ph),
                        min(1.0, (r.x1 - prect.x0) / pw), min(1.0, (r.y1 - prect.y0) / ph))

            hidden_here: list[HiddenSpan] = []
            hidden_boxes: list = []
            for span in page.get_texttrace():
                text = "".join(chr(c[0]) for c in span.get("chars", ()) if c[0] > 0)
                if not text.strip():
                    continue
                bbox = fitz.Rect(span["bbox"])
                text_chars += len(text.strip())
                reasons = _span_reasons(span, text, bbox, prect, arr, image_boxes)
                if reasons:
                    hidden_boxes.append(bbox)
                    hidden_here.append(HiddenSpan(location=f"Page {pno + 1}", text=text.strip(),
                                                  reasons=reasons, page=pno + 1, bbox=norm(bbox)))
            result.hidden += _merge(hidden_here)

            # Visible text, rebuilt in visual rows so labels sit next to values.
            spans = []
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    for s in line.get("spans", []):
                        t = s.get("text", "").strip()
                        if not t:
                            continue
                        r = fitz.Rect(s["bbox"])
                        if any((r & hb).get_area() >= 0.6 * max(r.get_area(), 1e-6)
                               for hb in hidden_boxes):
                            continue
                        spans.append(((r.y0 + r.y1) / 2, r.x0, max(r.height, 1.0), t))
            page_texts.append(_rows(spans))

            for link in page.get_links():
                uri = link.get("uri")
                if not uri:
                    continue
                rect = fitz.Rect(link["from"])
                shown = page.get_textbox(rect).strip() if not rect.is_empty else ""
                result.links.append(RawLink(url=uri, text=shown[:200] or None, location=f"Page {pno + 1}",
                                            page=pno + 1, bbox=norm(rect)))

            for annot in page.annots() or []:
                content = ((annot.info or {}).get("content") or "").strip()
                if content:
                    result.hidden.append(HiddenSpan(
                        location=f"Page {pno + 1} (comment)", text=content[:2000], page=pno + 1,
                        bbox=norm(annot.rect), reasons=["comment/annotation that is not printed"]))

        result.visible_text = "\n".join(page_texts)
        result.active = _pdf_active_content(doc)
        result.has_text_layer = text_chars >= TEXT_CHARS_FOR_TEXT_LAYER
        return result
    finally:
        doc.close()


PDF_DANGEROUS_KEYS = {
    "/JavaScript": "JavaScript code", "/JS": "JavaScript code", "/Launch": "a command that launches programs",
    "/SubmitForm": "a form that sends data to a website", "/ImportData": "an instruction to import data",
    "/RichMedia": "embedded Flash/media content", "/XFA": "an XFA form that can run scripts",
}
DANGEROUS_ATTACHMENTS = {"exe", "scr", "js", "vbs", "bat", "cmd", "msi", "jar", "hta", "lnk", "ps1",
                         "docm", "xlsm", "pptm", "dll", "iso", "zip", "rar", "7z", "html", "htm"}


def _pdf_active_content(doc) -> list[ActiveContent]:
    found: set[str] = set()
    for xref in range(1, doc.xref_length()):
        try:
            obj = doc.xref_object(xref, compressed=False)
        except Exception:
            continue
        for key, what in PDF_DANGEROUS_KEYS.items():
            if re.search(re.escape(key) + r"(?![A-Za-z])", obj):
                found.add(what)
    out: list[ActiveContent] = []
    if found:
        out.append(ActiveContent(
            id="active_pdf_code", title="PDF contains code that can run when opened", critical=True,
            points=60, detail=f"The PDF contains {', '.join(sorted(found))}. Invoices and letters never need "
                              "this; it is a common way to deliver malware or steal data. Don't open it in a "
                              "PDF reader on your work computer."))
    if doc.embfile_count():
        names = list(doc.embfile_names())
        exts = sorted({n.rsplit(".", 1)[-1].lower() for n in names if "." in n})
        risky = [e for e in exts if e in DANGEROUS_ATTACHMENTS]
        out.append(ActiveContent(
            id="active_pdf_attachment", title="PDF has files hidden inside it",
            critical=bool(risky), points=60 if risky else 25,
            detail=f"{len(names)} file{'s are' if len(names) != 1 else ' is'} attached inside the PDF"
                   + (f" ({', '.join('.' + e for e in exts)})" if exts else "")
                   + (". Some are program or archive types that can carry malware." if risky
                      else ". Check why a business document would need attachments.")))
    return out


# ------------------------------------------------------------------ Word (.docx)

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _on(el) -> bool:
    """A Word toggle property is on unless val is 0/false/off."""
    if el is None:
        return False
    return el.get(f"{W}val", "true").lower() not in ("0", "false", "off")


def _hex_rgb(value: str | None) -> np.ndarray | None:
    if not value or not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
        return None
    return np.array([int(value[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


HIGHLIGHTS = {"white": "FFFFFF", "yellow": "FFFF00", "green": "00FF00", "cyan": "00FFFF",
              "lightGray": "C0C0C0", "darkGray": "808080", "black": "000000"}


class _Styles:
    """Resolves run properties through character and paragraph style inheritance."""

    def __init__(self, styles_xml: bytes | None):
        self.rpr: dict[str, object] = {}
        self.based_on: dict[str, str] = {}
        self.default = None
        if not styles_xml:
            return
        from docx.oxml import parse_xml

        root = parse_xml(styles_xml)
        dflt = root.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr")
        self.default = dflt
        for st in root.findall(f"{W}style"):
            sid = st.get(f"{W}styleId")
            if not sid:
                continue
            self.rpr[sid] = st.find(f"{W}rPr")
            b = st.find(f"{W}basedOn")
            if b is not None:
                self.based_on[sid] = b.get(f"{W}val")

    def chain(self, style_id: str | None):
        seen = set()
        while style_id and style_id not in seen:
            seen.add(style_id)
            yield self.rpr.get(style_id)
            style_id = self.based_on.get(style_id)

    def find(self, run, para, tag: str):
        """First matching property element: run, run style, paragraph style, defaults."""
        rpr = run.find(f"{W}rPr")
        if rpr is not None and rpr.find(f"{W}{tag}") is not None:
            return rpr.find(f"{W}{tag}")
        candidates = []
        if rpr is not None and rpr.find(f"{W}rStyle") is not None:
            candidates += list(self.chain(rpr.find(f"{W}rStyle").get(f"{W}val")))
        ppr = para.find(f"{W}pPr")
        if ppr is not None and ppr.find(f"{W}pStyle") is not None:
            candidates += list(self.chain(ppr.find(f"{W}pStyle").get(f"{W}val")))
        else:
            candidates += list(self.chain("Normal"))
        candidates.append(self.default)
        for c in candidates:
            if c is not None and c.find(f"{W}{tag}") is not None:
                return c.find(f"{W}{tag}")
        return None


def _run_text(run) -> str:
    parts = []
    for el in run:
        if el.tag == f"{W}t":
            parts.append(el.text or "")
        elif el.tag == f"{W}tab":
            parts.append(" ")
        elif el.tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
    return "".join(parts)


def _run_reasons(run, para, styles: _Styles, location: str) -> list[str]:
    reasons: list[str] = []
    if _on(styles.find(run, para, "vanish")) or _on(styles.find(run, para, "specVanish")):
        reasons.append("formatted as hidden text in Word")
    sz = styles.find(run, para, "sz")
    if sz is not None:
        try:
            pt = int(sz.get(f"{W}val")) / 2
            if pt < MIN_HIDDEN_FONT_PT:
                reasons.append(f"microscopic {pt:.1f}pt font")
        except (TypeError, ValueError):
            pass
    color_el = styles.find(run, para, "color")
    color = _hex_rgb(color_el.get(f"{W}val") if color_el is not None else None)
    hl = styles.find(run, para, "highlight")
    shd = styles.find(run, para, "shd")
    background = _hex_rgb(HIGHLIGHTS.get(hl.get(f"{W}val"))) if hl is not None else None
    if background is None and shd is not None:
        background = _hex_rgb(shd.get(f"{W}fill"))
    if color is not None:
        bg = background if background is not None else np.array([255.0, 255.0, 255.0])
        if float(np.abs(color - bg).max()) < 40:
            reasons.append("white text on a white page" if bg.min() > 230
                           else "text colour matches its highlight")
    if location == "Comment":
        reasons.append("in a Word comment, not part of the printed document")
    return reasons


def _part_location(partname: str) -> str | None:
    name = partname.rsplit("/", 1)[-1]
    if name == "document.xml":
        return "Body"
    if name.startswith("header"):
        return "Header"
    if name.startswith("footer"):
        return "Footer"
    if name in ("footnotes.xml", "endnotes.xml"):
        return "Footnote"
    if name == "comments.xml":
        return "Comment"
    return None


def extract_docx(data: bytes) -> Extracted:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = set(z.namelist())
        infos = z.infolist()
    except zipfile.BadZipFile as e:
        raise InvalidDocument("The file is not a readable document") from e
    if "word/document.xml" not in names:
        raise InvalidDocument("Only Word (.docx) documents are supported")
    if len(infos) > MAX_DOCX_ENTRIES or sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED:
        raise InvalidDocument("The document is too large to analyse")
    content_types = z.read("[Content_Types].xml") if "[Content_Types].xml" in names else b""
    active = _docx_active_content(z, names, content_types)

    from docx.oxml import parse_xml

    styles = _Styles(z.read("word/styles.xml") if "word/styles.xml" in names else None)
    software = None
    if "docProps/app.xml" in names:
        m = re.search(rb"<Application>([^<]{1,80})</Application>", z.read("docProps/app.xml"))
        software = m.group(1).decode("utf-8", "replace") if m else None

    found_links: list[RawLink] = []
    order = ["Body", "Header", "Footer", "Footnote", "Comment"]
    parts = sorted(((loc, n) for n in names if n.startswith("word/") and n.endswith(".xml")
                    for loc in [_part_location(n)] if loc), key=lambda p: order.index(p[0]))

    visible_lines: list[str] = []
    hidden: list[HiddenSpan] = []
    for location, name in parts:
        root = parse_xml(z.read(name))
        found_links += _docx_links(z, names, name, root, location)
        # Key by the element itself (kept alive by the dict). id() is unsafe here:
        # lxml creates element proxies on the fly and their ids get reused.
        rows: dict = {}
        for para in root.iter(f"{W}p"):
            visible, para_hidden = [], []
            for run in para.iter(f"{W}r"):
                # Skip runs belonging to a nested paragraph (e.g. inside a text box).
                if next(run.iterancestors(f"{W}p"), None) is not para:
                    continue
                if next(run.iterancestors(f"{W}del"), None) is not None:
                    continue  # tracked deletion
                text = _run_text(run)
                if not text.strip():
                    visible.append(text)
                    continue
                reasons = _run_reasons(run, para, styles, location)
                if reasons:
                    before = "".join(visible).strip()[-80:]
                    if para_hidden and para_hidden[-1][1] == reasons and para_hidden[-1][3] == len(visible):
                        para_hidden[-1][0] += text
                    else:
                        para_hidden.append([text, reasons, before, len(visible)])
                else:
                    visible.append(text)
            line = "".join(visible).strip()
            for text, reasons, before, idx in para_hidden:
                after = "".join(visible[idx:]).strip()[:80]
                hidden.append(HiddenSpan(location=location, text=text.strip()[:2000],
                                         reasons=reasons, before=before, after=after))
            if not line:
                continue
            tr = next(para.iterancestors(f"{W}tr"), None)
            rows.setdefault(tr if tr is not None else para, []).append(line)
        visible_lines += [" ".join(cells) for cells in rows.values()]  # dicts keep insertion order

    return Extracted(kind="docx", visible_text="\n".join(visible_lines), hidden=hidden,
                     software=software, has_text_layer=True, links=found_links, active=active)


R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL_RE = re.compile(rb"<Relationship\b([^>]*)/?>", re.S)


def _attr(blob: bytes, name: str) -> str:
    m = re.search(rb"\b" + name.encode() + rb'="([^"]*)"', blob)
    return m.group(1).decode("utf-8", "replace") if m else ""


def _rels(z: zipfile.ZipFile, names: set[str], part: str) -> dict[str, tuple[str, str, str]]:
    """Relationship id -> (type, target, mode) for one part."""
    folder, base = part.rsplit("/", 1)
    rel_name = f"{folder}/_rels/{base}.rels"
    if rel_name not in names:
        return {}
    out = {}
    for m in REL_RE.finditer(z.read(rel_name)):
        a = m.group(1)
        out[_attr(a, "Id")] = (_attr(a, "Type").rsplit("/", 1)[-1], _attr(a, "Target"), _attr(a, "TargetMode"))
    return out


def _docx_links(z, names, part: str, root, location: str) -> list[RawLink]:
    rels = _rels(z, names, part)
    out: list[RawLink] = []
    for h in root.iter(f"{W}hyperlink"):
        rid = h.get(f"{R_NS}id")
        if rid and rid in rels and rels[rid][0] == "hyperlink":
            shown = "".join((t.text or "") for t in h.iter(f"{W}t")).strip()
            out.append(RawLink(url=rels[rid][1], text=shown[:200] or None, location=location))
    for instr in root.iter(f"{W}instrText"):
        m = re.search(r'HYPERLINK\s+"([^"]+)"', instr.text or "")
        if m:
            out.append(RawLink(url=m.group(1), location=location))
    return out


def _docx_active_content(z, names: set[str], content_types: bytes) -> list[ActiveContent]:
    out: list[ActiveContent] = []
    if b"macroEnabled" in content_types or any(n.lower().endswith("vbaproject.bin") for n in names):
        out.append(ActiveContent(
            id="active_macros", title="Word document contains macros", critical=True, points=60,
            detail="Macros are small programs inside the document. Invoices and letters never need them, "
                   "and macros are one of the most common ways malware gets into businesses. Don't open it "
                   "in Word or click 'Enable content'."))
    external = []
    for part in ("word/settings.xml", "word/document.xml"):
        for _rid, (rtype, target, mode) in _rels(z, names, part).items():
            if mode == "External" and rtype in ("attachedTemplate", "oleObject", "frame", "subDocument"):
                external.append((rtype, target))
    if external:
        out.append(ActiveContent(
            id="active_remote_template", title="Document loads content from the internet", critical=True,
            points=60,
            detail="When opened, this document fetches a template or object from an outside website. "
                   "This is a known way to sneak malware past email filters."))
    embedded = [n for n in names if n.startswith("word/embeddings/")]
    if embedded:
        exts = sorted({n.rsplit(".", 1)[-1].lower() for n in embedded if "." in n})
        out.append(ActiveContent(
            id="active_embedded", title="Document has embedded objects", points=20,
            detail=f"{len(embedded)} object{'s are' if len(embedded) != 1 else ' is'} embedded in the "
                   f"document ({', '.join('.' + e for e in exts)}). Don't double-click embedded icons in "
                   "documents from people you don't know."))
    return out
