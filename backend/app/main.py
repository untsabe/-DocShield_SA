"""DocShield SA API."""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

import zipfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import (
    classify, config, explainer, forensics, identity_check, link_scan, ocr, promptguard, threat_intel,
)
from .security import SecurityMiddleware
from .analysis import analyse
from .models import (
    AnalysisResult, DocumentType, ExplainRequest, TypeChoice, ExplainResponse, IdentityCheckRequest,
    IdentityCheckResult, LinkCheckResult, LinkRequest, LinkScanRequest, LinkScanResult,
)

app = FastAPI(
    title="DocShield SA API",
    description="Screens invoices, supplier letters and contracts for phishing links, hidden AI "
                "instructions and invoice-fraud red flags; also screens IDs, payslips and statements.",
    version="1.0.0",
    # The API docs are a map for attackers: only served outside production.
    docs_url="/docs" if config.EXPOSE_DOCS else None,
    redoc_url=None,
    openapi_url="/openapi.json" if config.EXPOSE_DOCS else None,
)
# Middleware added last runs first: SecurityMiddleware wraps everything.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,  # the API uses no cookies or auth headers
    max_age=600,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)
app.add_middleware(SecurityMiddleware)

_hits: dict[str, deque[float]] = defaultdict(deque)
_MAX_TRACKED_CLIENTS = 10_000

_log = logging.getLogger("uvicorn.error")
_log.info("OCR (Tesseract): %s", "available" if ocr.is_available() else "NOT FOUND")
_log.info("Links: %s", threat_intel.status())
_log.info("Prompt Guard: %s", promptguard.status() if not promptguard.enabled()
          else f"loading {promptguard.model_id()} in the background")
promptguard.warm_up()
_log.info(
    "Explanations: %s", f"Claude ({explainer.MODEL}), with free built-in fallback"
    if explainer.is_enabled() else "free built-in mode (optional: add ANTHROPIC_API_KEY to backend/.env)",
)


def _rate_limit(client: str) -> None:
    now = time.monotonic()
    if len(_hits) > _MAX_TRACKED_CLIENTS:  # don't let many fake clients fill memory
        for key in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
            del _hits[key]
    q = _hits[client]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MINUTE:
        _log.warning("Rate limit hit")
        raise HTTPException(429, "Too many scans. Please wait a minute and try again.",
                            headers={"Retry-After": "60"})
    q.append(now)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the type only: messages can contain document content. Never return internals.
    _log.error("Unhandled %s on %s", type(exc).__name__, request.url.path)
    return JSONResponse({"detail": "Something went wrong. Please try again."}, status_code=500)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "ocr_available": ocr.is_available(),
        "heic_supported": forensics.HEIC_SUPPORTED,
        "ai_explainer_available": True,  # built-in explanations always work
        "ai_mode": explainer.mode(),  # "claude" or "built-in"
        "prompt_guard": promptguard.status(),
        "identity_provider": identity_check.PROVIDER,
        "threat_intel": threat_intel.status(),
        "threat_intel_providers": threat_intel.providers(),
        "file_types": ["image/jpeg", "image/png", "image/webp", "application/pdf",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
        "document_types": [t.value for t in DocumentType],
        "max_upload_mb": config.MAX_UPLOAD_BYTES // (1024 * 1024),
    }


@app.post("/api/analyze", response_model=AnalysisResult)
async def analyze(
    request: Request,
    file: UploadFile = File(...),
    document_type: str = Form("auto"),
    consent: bool = Form(False),
) -> AnalysisResult:
    if not consent:
        raise HTTPException(400, "Please confirm POPIA consent before analysing a document.")
    if document_type == "auto":
        doc_type = None
    else:
        try:
            doc_type = DocumentType(document_type)
        except ValueError as e:
            raise HTTPException(422, "Unknown document type.") from e
    _rate_limit(request.client.host if request.client else "unknown")

    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    await file.close()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_BYTES // 2**20}MB.")
    try:
        return await run_in_threadpool(analyse, data, doc_type)
    except classify.NeedsDocumentType as e:
        choice = TypeChoice(message=e.detection.reason, suggestions=e.detection.suggestions)
        raise HTTPException(422, choice.model_dump(mode="json")) from e
    except forensics.InvalidImage as e:
        raise HTTPException(415, str(e)) from e
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError) as e:
        raise HTTPException(415, "The file is damaged or not a supported document.") from e
    finally:
        del data  # drop the only reference to the upload


@app.post("/api/explain", response_model=ExplainResponse)
async def explain(request: Request, body: ExplainRequest) -> ExplainResponse:
    """Optional plain-language explanation of a result. Never affects the verdict."""
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        return await run_in_threadpool(explainer.explain, body.context, body.token, body.question)
    except explainer.InvalidContext as e:
        _log.warning("Rejected explain request with an invalid signature")
        raise HTTPException(400, str(e)) from e
    except explainer.ExplainerUnavailable as e:
        raise HTTPException(503, str(e)) from e


@app.post("/api/verify-identity", response_model=IdentityCheckResult)
async def verify_identity(request: Request, body: IdentityCheckRequest) -> IdentityCheckResult:
    """Home Affairs alive/deceased check for an ID that was just scanned (demo mode by default)."""
    if not body.consent:
        raise HTTPException(400, "Please confirm you are authorised to verify this person's identity.")
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        return await run_in_threadpool(identity_check.check, body.ref)
    except identity_check.InvalidReference as e:
        raise HTTPException(400, str(e)) from e
    except NotImplementedError as e:
        raise HTTPException(503, str(e)) from e


def _doc_type(value: str) -> DocumentType | None:
    if value == "auto":
        return None
    try:
        return DocumentType(value)
    except ValueError as e:
        raise HTTPException(422, "Unknown document type.") from e


@app.post("/api/link/check", response_model=LinkCheckResult)
async def check_link(request: Request, body: LinkRequest) -> LinkCheckResult:
    """Stage 1: check a pasted download link without opening it."""
    if not body.consent:
        raise HTTPException(400, "Please confirm POPIA consent before checking a link.")
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        return await run_in_threadpool(link_scan.check_link, body.url)
    except link_scan.LinkRejected as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/link/scan", response_model=LinkScanResult)
async def scan_link(request: Request, body: LinkScanRequest) -> LinkScanResult:
    """Stage 2: the server downloads the link (SSRF-protected, in memory) and scans it."""
    if not body.consent:
        raise HTTPException(400, "Please confirm POPIA consent before scanning a link.")
    doc_type = _doc_type(body.document_type)
    _rate_limit(request.client.host if request.client else "unknown")
    try:
        return await run_in_threadpool(link_scan.scan_link, body.url, doc_type)
    except link_scan.LinkRejected as e:
        raise HTTPException(400, str(e)) from e
    except classify.NeedsDocumentType as e:
        choice = TypeChoice(message=e.detection.reason, suggestions=e.detection.suggestions)
        raise HTTPException(422, choice.model_dump(mode="json")) from e


# ------------------------------------------------------------------ website
# In production (Render, Docker) the built frontend is served from here, so the browser
# talks to one HTTPS origin: no CORS, and the strict CSP 'self' rules apply to everything.
# Registered last, so every /api route above takes priority.
_SITE = Path(config.FRONTEND_DIST).resolve() if config.FRONTEND_DIST else None
if _SITE and (_SITE / "index.html").is_file():
    if (_SITE / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=_SITE / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def website(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        candidate = (_SITE / path).resolve()
        # Real files (favicon etc.) only from inside the site folder; everything else is the app.
        if path and candidate.is_relative_to(_SITE) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_SITE / "index.html")
    _log.info("Website: serving %s", _SITE)
