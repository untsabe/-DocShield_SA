import io
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import ocr  # noqa: E402


def luhn_digit(first12: str) -> str:
    for z in "0123456789":
        from app.validators.sa_id import luhn_valid
        if luhn_valid(first12 + z):
            return z
    raise AssertionError


def make_id(yymmdd: str = "910725", seq: str = "5800", cit: str = "0", a: str = "8") -> str:
    first12 = yymmdd + seq + cit + a
    return first12 + luhn_digit(first12)


def document_image(fmt: str = "JPEG", size=(1200, 800), lines=None, **save) -> bytes:
    rng = np.random.default_rng(1)
    base = np.full((size[1], size[0], 3), 225, np.uint8)
    base += rng.integers(0, 12, base.shape, dtype=np.uint8)  # paper texture
    img = Image.fromarray(base)
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines or ["DOCUMENT"] * 12):
        d.text((60, 40 + i * 55), line, fill=(20, 20, 30))
        d.rectangle((60, 70 + i * 55, 700, 72 + i * 55), fill=(90, 90, 120))
    buf = io.BytesIO()
    img.save(buf, fmt, **save)
    return buf.getvalue()


@pytest.fixture
def fake_ocr(monkeypatch):
    """Replace Tesseract with fixed text so tests are deterministic."""
    state = {"text": "", "confidence": 90.0, "available": True}

    def extract(_gray):
        return ocr.OcrOutput(available=state["available"], text=state["text"],
                             confidence=state["confidence"])

    monkeypatch.setattr(ocr, "extract_text", extract)
    return state
