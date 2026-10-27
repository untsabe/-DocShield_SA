"""DocShield SA API."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from . import config, forensics, ocr
from .analysis import analyse
from .models import AnalysisResult, DocumentType

app = FastAPI(
    title="DocShield SA API",
    description="Document fraud screening for South African IDs, payslips and proof of address.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_hits: dict[str, deque[float]] = defaultdict(deque)


def _rate_limit(client: str) -> None:
    now = time.monotonic()
    q = _hits[client]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= config.RATE_LIMIT_PER_MINUTE:
        raise HTTPException(429, "Too many scans. Please wait a minute and try again.")
    q.append(now)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "ocr_available": ocr.is_available(),
        "heic_supported": forensics.HEIC_SUPPORTED,
        "document_types": [t.value for t in DocumentType],
        "max_upload_mb": config.MAX_UPLOAD_BYTES // (1024 * 1024),
    }


@app.post("/api/analyze", response_model=AnalysisResult)
async def analyze(
    request: Request,
    file: UploadFile = File(...),
    document_type: DocumentType = Form(...),
    consent: bool = Form(False),
) -> AnalysisResult:
    if not consent:
        raise HTTPException(400, "Please confirm POPIA consent before analysing a document.")
    _rate_limit(request.client.host if request.client else "unknown")

    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    await file.close()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_BYTES // 2**20}MB.")
    try:
        return await run_in_threadpool(analyse, data, document_type)
    except forensics.InvalidImage as e:
        raise HTTPException(415, str(e)) from e
    finally:
        del data  # drop the only reference to the upload
