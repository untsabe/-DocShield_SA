"""HTTP-level protections: HTTPS only, security headers, request size limits and
cross-site request blocking.

These are plain ASGI middleware so they run before any request body is read.
"""
from __future__ import annotations

import json
import logging

from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartParser

from . import config

_log = logging.getLogger("uvicorn.error")

# Uploads (IDs, payslips) must never touch the disk. Starlette spools file parts over
# 1MB to a temp file; raise that above the upload limit so they stay in memory only.
MultiPartParser.spool_max_size = config.MAX_UPLOAD_BYTES + 1024 * 1024

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
UPLOAD_PATHS = {"/api/analyze"}
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")

HEALTH_PATH = "/healthz"  # liveness probe for the hosting platform (Render): no data, no checks

# The API only returns JSON, so its pages may load nothing and may not be framed.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# The website (served from frontend/dist): same rules as deploy/Caddyfile and vite.config.ts.
SITE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; img-src 'self' blob: data:; connect-src 'self'; "
            "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; "
            "upgrade-insecure-requests")
PERMISSIONS_POLICY = ("camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
                      "interest-cohort=()")


def _headers(scope) -> dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}


async def _send_json(send, status: int, detail: str, extra: list | None = None) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
        (b"cache-control", b"no-store"), *(extra or []),
    ]})
    await send({"type": "http.response.body", "body": body})


class BodyTooLarge(HTTPException):
    def __init__(self):
        super().__init__(413, "The request is too large.")


class SecurityMiddleware:
    """Outermost layer of the API.

    - Rejects plain HTTP when REQUIRE_HTTPS is on (stops downgrade / man-in-the-middle).
    - Rejects state-changing requests sent by another website (CSRF / drive-by abuse).
    - Caps request bodies before they are read (memory and disk exhaustion).
    - Adds HSTS, CSP, anti-framing, no-sniff, no-cache and isolation headers.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = _headers(scope)
        method, path = scope["method"], scope["path"]
        https = scope.get("scheme") == "https"

        if path == HEALTH_PATH and method in ("GET", "HEAD"):
            # Answered before the HTTPS and Host checks: platform probes use plain HTTP and
            # an internal host name. It reveals nothing.
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"text/plain"), (b"cache-control", b"no-store")]})
            return await send({"type": "http.response.body", "body": b"ok"})

        if config.REQUIRE_HTTPS and not https:
            _log.warning("Refused plain-HTTP request to %s", path)
            return await _send_json(send, 403, "HTTPS is required.")

        if method in UNSAFE_METHODS:
            origin = headers.get("origin")
            # Browsers send "Origin: null" for a same-site POST when the page's referrer policy is
            # no-referrer (ours is). Sec-Fetch-Site can't be set by page scripts, so it vouches.
            if origin == "null" and headers.get("sec-fetch-site") == "same-origin":
                origin = None
            if origin is not None and origin not in config.ALLOWED_ORIGINS:
                _log.warning("Refused cross-origin %s %s from %s", method, path, origin[:100])
                return await _send_json(send, 403, "Requests from this website are not allowed.")
            if headers.get("sec-fetch-site") == "cross-site":
                _log.warning("Refused cross-site %s %s", method, path)
                return await _send_json(send, 403, "Requests from this website are not allowed.")

        limit = (config.MAX_UPLOAD_BYTES + 64 * 1024) if path in UPLOAD_PATHS else config.MAX_JSON_BYTES
        declared = headers.get("content-length")
        if declared is not None:
            if not declared.isdigit():
                return await _send_json(send, 400, "Invalid Content-Length.")
            if int(declared) > limit:
                return await _send_json(send, 413, "The request is too large.")

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLarge()
            return message

        started = False

        async def secure_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                out = [(k, v) for k, v in message.get("headers", [])
                       if k.lower() not in (b"server", b"x-powered-by")]
                out += _security_headers(path, https)
                message = {**message, "headers": out}
            await send(message)

        try:
            await self.app(scope, limited_receive, secure_send)
        except BodyTooLarge:
            if not started:
                await _send_json(send, 413, "The request is too large.", _security_headers(path, https))


def _security_headers(path: str, https: bool) -> list[tuple[bytes, bytes]]:
    h = {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "permissions-policy": PERMISSIONS_POLICY,
        "cross-origin-opener-policy": "same-origin",
        "cross-origin-resource-policy": "same-origin",
        "x-permitted-cross-domain-policies": "none",
    }
    if path.startswith("/api/") or path.startswith(DOCS_PATHS):
        h["cache-control"] = "no-store"  # results contain personal data
        h["pragma"] = "no-cache"
        if not (config.EXPOSE_DOCS and path.startswith(DOCS_PATHS)):
            h["content-security-policy"] = API_CSP  # Swagger UI needs scripts, the API doesn't
    else:
        h["content-security-policy"] = SITE_CSP
        # Built assets have content hashes in their names, so they never change.
        h["cache-control"] = ("public, max-age=31536000, immutable" if path.startswith("/assets/")
                              else "no-cache")
    if config.PRODUCTION:
        h["strict-transport-security"] = f"max-age={config.HSTS_SECONDS}; includeSubDomains; preload"
    elif https:
        # HSTS on localhost would force HTTPS on every local project for every port.
        # max-age=0 tells browsers to forget any earlier localhost HSTS rule.
        h["strict-transport-security"] = "max-age=0"
    return [(k.encode(), v.encode()) for k, v in h.items()]
