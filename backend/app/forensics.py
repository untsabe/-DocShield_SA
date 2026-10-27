"""Image loading, quality metrics, metadata checks and Error Level Analysis."""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from . import config

Image.MAX_IMAGE_PIXELS = config.MAX_IMAGE_PIXELS

try:  # HEIC (iPhone photo) support is optional
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIC_SUPPORTED = True
except Exception:  # pragma: no cover - depends on optional package
    HEIC_SUPPORTED = False

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"} | ({"HEIF"} if HEIC_SUPPORTED else set())
EDITING_SOFTWARE = (
    "photoshop", "gimp", "canva", "pixlr", "paint.net", "affinity", "illustrator",
    "lightroom", "snapseed", "picsart", "fotor", "photopea", "corel", "inkscape",
    # PDF editors
    "ilovepdf", "sejda", "pdfescape", "smallpdf", "pdffiller", "dochub", "pdf-xchange editor",
    "foxit phantompdf", "pdf editor", "pdfelement",
)


class InvalidImage(ValueError):
    pass


@dataclass
class LoadedImage:
    image: Image.Image  # RGB, orientation-corrected, downscaled
    source_format: str
    software: str | None


def load_image(data: bytes) -> LoadedImage:
    try:
        Image.open(io.BytesIO(data)).verify()  # structural check before decoding
        img = Image.open(io.BytesIO(data))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_FORMATS:
            raise InvalidImage(f"Unsupported image format: {fmt or 'unknown'}")
        software = None
        try:
            sw = img.getexif().get(305)  # EXIF "Software" tag
            software = str(sw).strip() if sw else None
        except Exception:
            pass
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Image.DecompressionBombError as e:
        raise InvalidImage("Image dimensions are too large") from e
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        if isinstance(e, InvalidImage):
            raise
        raise InvalidImage("The file is not a readable image") from e
    if min(img.size) < 50:
        raise InvalidImage("Image is too small to analyse")
    if max(img.size) > config.PROCESSING_MAX_SIDE:
        img.thumbnail((config.PROCESSING_MAX_SIDE, config.PROCESSING_MAX_SIDE), Image.LANCZOS)
    return LoadedImage(image=img, source_format=fmt, software=software)


def editing_software(software: str | None) -> str | None:
    if not software:
        return None
    # Return only the matched product name: the raw metadata string is
    # attacker-controlled and must not be echoed into findings.
    s = software.lower()
    return next((k.title() for k in EDITING_SOFTWARE if k in s), None)


def to_gray(img: Image.Image) -> np.ndarray:
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2GRAY)


@dataclass
class Quality:
    width: int
    height: int
    sharpness: float
    brightness: float
    glare_ratio: float


def measure_quality(img: Image.Image) -> Quality:
    gray = to_gray(img)
    # Normalise width so sharpness is comparable across image sizes.
    scale = 1000 / gray.shape[1]
    norm = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sharpness = float(cv2.Laplacian(norm, cv2.CV_64F).var())
    brightness = float(gray.mean())
    glare = float((gray >= 250).mean())
    return Quality(img.width, img.height, round(sharpness, 1), round(brightness, 1), round(glare, 4))


@dataclass
class Ela:
    image_data_url: str
    anomaly_ratio: float
    level: str  # low | moderate | high


def error_level_analysis(img: Image.Image, quality: int = 90, grid: int = 16) -> Ela:
    """Re-save as JPEG and measure how unevenly regions change.

    Areas pasted in or edited after the last save often recompress differently
    from the rest. This is supporting evidence only: lighting, texture and
    earlier recompression (e.g. messaging apps) also affect the result.
    """
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    resaved = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    a = np.asarray(img, dtype=np.int16)
    b = np.asarray(resaved, dtype=np.int16)
    diff = np.abs(a - b).max(axis=2).astype(np.float32)

    # Compare each block's error against its texture: text and edges naturally
    # show more error than flat backgrounds, so raw error alone is misleading.
    gray = to_gray(img).astype(np.float32)
    texture = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    h, w = diff.shape
    bh, bw = max(h // grid, 1), max(w // grid, 1)
    ratios = []
    for y in range(0, h - bh + 1, bh):
        for x in range(0, w - bw + 1, bw):
            err = float(diff[y:y + bh, x:x + bw].mean())
            tex = float(texture[y:y + bh, x:x + bw].mean()) + 1.0
            ratios.append(err / tex)
    arr = np.array(ratios)
    median = float(np.median(arr)) + 1e-6
    top = float(np.percentile(arr, 99))
    anomaly_ratio = round(top / median, 2)
    if anomaly_ratio >= 6.0:
        level = "high"
    elif anomaly_ratio >= 4.0:
        level = "moderate"
    else:
        level = "low"

    peak = float(np.percentile(diff, 99.5)) or 1.0
    vis = np.clip(diff * (255.0 / peak), 0, 255).astype(np.uint8)
    vis = cv2.cvtColor(cv2.applyColorMap(vis, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)
    out = Image.fromarray(vis)
    out.thumbnail((1000, 1000))
    png = io.BytesIO()
    out.save(png, "PNG", optimize=True)
    data_url = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
    return Ela(data_url, anomaly_ratio, level)
