r"""Run every generated test document through the API and compare verdicts.

Uses the app in-process, so no server is needed. Real Tesseract OCR is used
when installed; without it, text-based expectations cannot be met.

Usage (from the backend folder):
    .venv\Scripts\python tools\run_test_documents.py [documents_dir]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from app import config, ocr  # noqa: E402
from app.main import app  # noqa: E402

DOCS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "test-documents"


def main() -> int:
    config.RATE_LIMIT_PER_MINUTE = 10_000
    manifest = json.loads((DOCS / "manifest.json").read_text())
    client = TestClient(app)
    print(f"OCR available: {ocr.is_available()}\n")
    failures = 0
    for item in manifest:
        data = (DOCS / item["file"]).read_bytes()
        r = client.post("/api/analyze", files={"file": (item["file"], data, "image/jpeg")},
                        data={"document_type": item["document_type"], "consent": "true"})
        got = r.json()["verdict"] if r.status_code == 200 else "REJECTED"
        ok = got == item["expected"]
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {item['file']:<42} expected {item['expected']:<8} got {got}")
        if not ok and r.status_code == 200:
            for f in r.json()["findings"]:
                if f["status"] in ("warn", "fail"):
                    print(f"        - {f['title']}: {f['detail']}")
    print(f"\n{len(manifest) - failures}/{len(manifest)} matched expectations")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
