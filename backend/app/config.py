"""Runtime settings, read from environment variables with safe defaults."""
import os


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _list(name: str, default: str) -> list[str]:
    return [v.strip() for v in os.getenv(name, default).split(",") if v.strip()]


# "production" turns on every hardening switch below unless it is set explicitly.
ENV = os.getenv("DOCSHIELD_ENV", "development").strip().lower()
PRODUCTION = ENV == "production"

# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. veriguard.onrender.com); add a custom
# domain with DOCSHIELD_PUBLIC_HOSTS=veriguard.co.za,www.veriguard.co.za
PUBLIC_HOSTS = [h for h in [os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()]
                + [v.strip().lower() for v in os.getenv("DOCSHIELD_PUBLIC_HOSTS", "").split(",")] if h]
# The built website (frontend/dist). When it exists the API serves it too, on the same origin.
FRONTEND_DIST = os.getenv("DOCSHIELD_FRONTEND_DIST", "")

MAX_UPLOAD_BYTES = int(os.getenv("DOCSHIELD_MAX_UPLOAD_MB", "10")) * 1024 * 1024
MAX_JSON_BYTES = 64 * 1024  # /api/explain and /api/verify-identity bodies are small
MAX_IMAGE_PIXELS = 40_000_000  # guards against decompression bombs
PROCESSING_MAX_SIDE = 2400  # images are downscaled to this before analysis
_DEV_ORIGINS = ("https://localhost:5180,https://127.0.0.1:5180,https://localhost:4180,"
                "http://localhost:5180,http://127.0.0.1:5180,http://localhost:4180")
ALLOWED_ORIGINS = (_list("DOCSHIELD_ALLOWED_ORIGINS", "" if PRODUCTION else _DEV_ORIGINS)
                   + [f"https://{h}" for h in PUBLIC_HOSTS])
# Host headers the API answers to (blocks Host-header attacks and DNS rebinding).
ALLOWED_HOSTS = (_list("DOCSHIELD_ALLOWED_HOSTS", "" if PRODUCTION else "localhost,127.0.0.1,testserver")
                 + PUBLIC_HOSTS)
RATE_LIMIT_PER_MINUTE = int(os.getenv("DOCSHIELD_RATE_LIMIT_PER_MINUTE", "30"))
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")

# Refuse plain-HTTP requests and send HSTS. Behind a TLS proxy, run uvicorn with
# --proxy-headers so it sees the original https scheme.
REQUIRE_HTTPS = _flag("DOCSHIELD_REQUIRE_HTTPS", "1" if PRODUCTION else "0")
HSTS_SECONDS = int(os.getenv("DOCSHIELD_HSTS_SECONDS", "63072000"))  # 2 years
# Swagger UI (/docs) and the OpenAPI schema are a map of the API: off in production.
EXPOSE_DOCS = _flag("DOCSHIELD_EXPOSE_DOCS", "0" if PRODUCTION else "1")

SECRET = os.getenv("DOCSHIELD_SECRET", "")
if PRODUCTION and not ALLOWED_HOSTS:
    raise RuntimeError("Set DOCSHIELD_PUBLIC_HOSTS (or DOCSHIELD_ALLOWED_HOSTS) to the site's domain name.")
if PRODUCTION and len(SECRET) < 32:
    raise RuntimeError(
        "DOCSHIELD_SECRET must be set to a random value of at least 32 characters in production. "
        "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
    )
