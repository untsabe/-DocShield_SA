"""Runtime settings, read from environment variables with safe defaults."""
import os

MAX_UPLOAD_BYTES = int(os.getenv("DOCSHIELD_MAX_UPLOAD_MB", "10")) * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000  # guards against decompression bombs
PROCESSING_MAX_SIDE = 2400  # images are downscaled to this before analysis
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "DOCSHIELD_ALLOWED_ORIGINS",
        "http://localhost:5180,http://127.0.0.1:5180,http://localhost:4180",
    ).split(",")
    if o.strip()
]
RATE_LIMIT_PER_MINUTE = int(os.getenv("DOCSHIELD_RATE_LIMIT_PER_MINUTE", "30"))
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")
