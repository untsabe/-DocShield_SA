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
                c = float(data["conf"][i])
                if c >= 0:
                    confs.append(c)
        if words:
            lines.append(" ".join(words))
        texts.append("\n".join(lines))
    if not texts:
        return OcrOutput(available=False)
    conf = round(float(np.mean(confs)), 1) if confs else None
    return OcrOutput(available=True, text="\n".join(texts), confidence=conf)
