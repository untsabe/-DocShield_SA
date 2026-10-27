"""Tesseract OCR wrapper. Extracted text stays in process memory only."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np

from . import config

WINDOWS_DEFAULTS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
]


@dataclass
class OcrOutput:
    available: bool
    text: str = ""
    confidence: float | None = None


@lru_cache(maxsize=1)
def tesseract_path() -> str | None:
    candidates = [config.TESSERACT_CMD] if config.TESSERACT_CMD else []
    found = shutil.which("tesseract")
    if found:
        candidates.append(found)
    candidates += WINDOWS_DEFAULTS
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def is_available() -> bool:
    return tesseract_path() is not None


def _threshold(gray: np.ndarray) -> np.ndarray:
    gray = cv2.bilateralFilter(gray, 7, 50, 50)
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )


def _tesseract_lines(data: dict) -> str:
    lines: list[str] = []
    words: list[str] = []
    line_key = None
    for i, word in enumerate(data["text"]):
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if key != line_key and words:
            lines.append(" ".join(words))
            words = []
        line_key = key
        if word.strip():
            words.append(word)
    if words:
        lines.append(" ".join(words))
    return "\n".join(lines)


def _visual_rows(data: dict) -> str:
    """Group words into rows by vertical position, then order each row left to right."""
    words = [
        (data["top"][i] + data["height"][i] / 2, data["left"][i], data["height"][i], w)
        for i, w in enumerate(data["text"])
        if w.strip() and float(data["conf"][i]) >= 0
    ]
    if not words:
        return ""
    tolerance = float(np.median([h for _, _, h, _ in words])) * 0.6
    rows: list[list[tuple]] = []
    for word in sorted(words):
        if rows and abs(word[0] - rows[-1][0][0]) <= tolerance:
            rows[-1].append(word)
        else:
            rows.append([word])
    return "\n".join(" ".join(w[3] for w in sorted(row, key=lambda w: w[1])) for row in rows)


def reveal_faint_text(gray: np.ndarray, min_contrast: int = 10) -> np.ndarray:
    """Turn anything slightly darker than the local background into black text.

    Hidden prompt-injection text is often printed in a colour very close to the
    paper, which normal OCR skips. Paper texture is below the threshold.
    """
    background = cv2.medianBlur(gray, 31)
    diff = cv2.subtract(background, gray)
    return np.where(diff > min_contrast, 0, 255).astype(np.uint8)


def faint_lines(gray: np.ndarray) -> list[tuple[str, tuple[float, float, float, float]]]:
    """OCR the contrast-boosted image and return each text line with its box.

    Boxes are fractions of the image size, so the frontend can highlight them.
    Used only for manipulation screening, never for the document rules.
    """
    path = tesseract_path()
    if not path:
        return []
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = path
    h, w = gray.shape[:2]
    try:
        data = pytesseract.image_to_data(reveal_faint_text(gray), lang="eng", config="--psm 3",
                                         output_type=pytesseract.Output.DICT, timeout=30)
    except Exception:
        return []
    lines: dict[tuple, list[int]] = {}
    for i, word in enumerate(data["text"]):
        if word.strip() and float(data["conf"][i]) >= 0:
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(i)
    out = []
    for idx in lines.values():
        text = " ".join(data["text"][i] for i in idx)
        x0 = min(data["left"][i] for i in idx)
        y0 = min(data["top"][i] for i in idx)
        x1 = max(data["left"][i] + data["width"][i] for i in idx)
        y1 = max(data["top"][i] + data["height"][i] for i in idx)
        out.append((text, (x0 / w, y0 / h, x1 / w, y1 / h)))
    return out


def extract_faint_text(gray: np.ndarray) -> str:
    """Plain text of the contrast-boosted OCR pass."""
    return "\n".join(t for t, _ in faint_lines(gray))


def extract_text(gray: np.ndarray) -> OcrOutput:
    path = tesseract_path()
    if not path:
        return OcrOutput(available=False)
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = path
    h, w = gray.shape[:2]
    if max(h, w) < 1600:
        scale = 1600 / max(h, w)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    texts: list[str] = []
    confs: list[float] = []
    # Read both the plain greyscale and a thresholded copy: photos taken in
    # uneven light often read better one way than the other.
    for img in (gray, _threshold(gray)):
        try:
            data = pytesseract.image_to_data(
                img, lang="eng", config="--psm 3",
                output_type=pytesseract.Output.DICT, timeout=30,
            )
        except Exception:
            continue
        for i, word in enumerate(data["text"]):
            c = float(data["conf"][i])
            if word.strip() and c >= 0:
                confs.append(c)
        # Visual rows first (keeps "Sex  F" together on cards where Tesseract
        # reads labels and values as separate columns), then Tesseract's own
        # line order as a fallback for skewed photos.
        texts.append(_visual_rows(data))
        texts.append(_tesseract_lines(data))
    if not texts:
        return OcrOutput(available=False)
    conf = round(float(np.mean(confs)), 1) if confs else None
    return OcrOutput(available=True, text="\n".join(texts), confidence=conf)
