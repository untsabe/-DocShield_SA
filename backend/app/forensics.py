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


# Phone scanner and capture apps. They legitimately crop, enhance and recompress,
# so they are not "editing software", but they make ELA unreliable.
SCANNER_APPS = (
    "camscanner", "adobe scan", "microsoft lens", "office lens", "genius scan", "tinyscanner",
    "tiny scanner", "scanner pro", "clear scanner", "notebloc", "swiftscan", "simplescan",
    "google drive", "notes", "scanbot", "docscanner", "doc scanner",
)
# Below this JPEG quality the photo has almost certainly been recompressed by an
# app (WhatsApp, email, scanner apps); phone cameras save at roughly 90-95.
APP_RECOMPRESSED_BELOW = 90
WHITENED_MEDIAN = 245  # scanner "document" filters push the background to pure white

_STD_LUMA_QTABLE = np.array([
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99], dtype=float)


class InvalidImage(ValueError):
    pass


def jpeg_quality(img: Image.Image) -> int | None:
    """Estimate the JPEG quality (1-100) a file was saved at, from its quantisation table."""
    tables = getattr(img, "quantization", None)
    if not tables or 0 not in tables:
        return None
    scale = float(np.mean(np.asarray(tables[0], dtype=float))) / _STD_LUMA_QTABLE.mean() * 100
    q = 100 - scale / 2 if scale <= 100 else 5000 / scale
    return int(round(max(1, min(100, q))))


@dataclass
class LoadedImage:
    image: Image.Image  # RGB, orientation-corrected, downscaled
    source_format: str
    software: str | None
    jpeg_quality: int | None = None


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
        quality = jpeg_quality(img) if fmt == "JPEG" else None
        if fmt == "JPEG" and max(img.size) > config.PROCESSING_MAX_SIDE:
            # Large phone photos (48MP+) would take hundreds of MB to decode at full size and
            # are downscaled below anyway: let the JPEG decoder skip the detail we'd throw away.
            scale = config.PROCESSING_MAX_SIDE / max(img.size)
            img.draft("RGB", (int(img.width * scale), int(img.height * scale)))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Image.DecompressionBombError as e:
        raise InvalidImage("Image dimensions are too large") from e
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
        if isinstance(e, InvalidImage):
            raise
        raise InvalidImage("The file's contents are not a PDF, Word document or image, whatever its "
                           "name says, so it was not analysed") from e
    if min(img.size) < 50:
        raise InvalidImage("Image is too small to analyse")
    if max(img.size) > config.PROCESSING_MAX_SIDE:
        img.thumbnail((config.PROCESSING_MAX_SIDE, config.PROCESSING_MAX_SIDE), Image.LANCZOS)
    return LoadedImage(image=img, source_format=fmt, software=software, jpeg_quality=quality)


def scanner_app(software: str | None) -> str | None:
    if not software:
        return None
    s = software.lower()
    return next((k.title() for k in SCANNER_APPS if k in s), None)


def app_processing(loaded: LoadedImage, gray: np.ndarray) -> str | None:
    """Why this photo was probably re-processed by an app, or None if it looks untouched."""
    app = scanner_app(loaded.software)
    if app:
        return f"it was saved by the {app} scanner app"
    if float(np.median(gray)) >= WHITENED_MEDIAN:
        return "a scanner app's document filter has whitened the background"
    if loaded.jpeg_quality is not None and loaded.jpeg_quality < APP_RECOMPRESSED_BELOW:
        return ("it has been recompressed (as happens when a photo is sent over WhatsApp or email, "
                "or saved by a scanner app)")
    return None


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
    # Glare is one bright patch on an otherwise normal card: measure the largest
    # connected area of blown-out pixels. A scanner app's whitened background is
    # not glare, so whitened images report none.
    glare = 0.0
    if float(np.median(gray)) < WHITENED_MEDIAN:
        saturated = (gray >= 250).astype(np.uint8)
        n, _, stats, _ = cv2.connectedComponentsWithStats(saturated, 8)
        if n > 1:
            glare = float(stats[1:, cv2.CC_STAT_AREA].max()) / gray.size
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
    ratios, flat = [], []
    for y in range(0, h - bh + 1, bh):
        for x in range(0, w - bw + 1, bw):
            err = float(diff[y:y + bh, x:x + bw].mean())
            tex = float(texture[y:y + bh, x:x + bw].mean())
            # Blank paper, whitened backgrounds and glare carry no ELA signal and
            # would drag the median down, so they are left out of the statistic.
            (flat if tex < 2.0 else ratios).append(err / (tex + 1.0))
    arr = np.array(ratios if len(ratios) >= 10 else ratios + flat)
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
