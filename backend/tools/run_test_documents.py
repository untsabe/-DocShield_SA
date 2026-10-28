r"""Run every generated test document through the API and compare verdicts.

By default each file is uploaded WITHOUT a document type, exactly like the web
app: DocShield detects the type itself. When it can't tell, the runner answers
the "which type is this?" question with the manifest's type, like a user would.
Use --manual to always send the manifest's type instead.

Uses the app in-process, so no server is needed. Real Tesseract OCR is used
when installed; without it, text-based expectations cannot be met.

Usage (from the backend folder):
    .venv\Scripts\python tools\run_test_documents.py [--manual] [documents_dir]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

from app import config, ocr  # noqa: E402
from app.main import app  # noqa: E402

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
MANUAL = "--manual" in sys.argv
DOCS = Path(ARGS[0]) if ARGS else Path(__file__).resolve().parents[2] / "test-documents"


def main() -> int:
    config.RATE_LIMIT_PER_MINUTE = 10_000
    manifest = json.loads((DOCS / "manifest.json").read_text())
    client = TestClient(app)
    print(f"OCR available: {ocr.is_available()}   mode: {'manual type' if MANUAL else 'automatic type detection'}\n")
    failures, detected_ok, asked, wrong_type = 0, 0, 0, []

    def post(name, data, doc_type):
        return client.post("/api/analyze", files={"file": (name, data, "application/octet-stream")},
                           data={"document_type": doc_type, "consent": "true"})

    for item in manifest:
        data = (DOCS / item["file"]).read_bytes()
        note = ""
        r = post(item["file"], data, item["document_type"] if MANUAL else "auto")
        if r.status_code == 422 and isinstance(r.json().get("detail"), dict):
            asked += 1
            sugg = ",".join(r.json()["detail"]["suggestions"])
            note = f"asked (suggested {sugg})"
            r = post(item["file"], data, item["document_type"])
        elif r.status_code == 200 and not MANUAL:
            got_type = r.json()["document_type"]
            if got_type == item["document_type"]:
                detected_ok += 1
                note = f"detected {got_type}"
            else:
                wrong_type.append(item["file"])
                note = f"detected {got_type} (manifest: {item['document_type']})"
        got = r.json()["verdict"] if r.status_code == 200 else "REJECTED"
        ok = got == item["expected"]
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {item['file']:<50} expected {item['expected']:<8} got {got:<8} {note}")
        if not ok and r.status_code == 200:
            for f in r.json()["findings"]:
                if f["status"] in ("warn", "fail"):
                    print(f"        - {f['title']}: {f['detail']}")
    print(f"\n{len(manifest) - failures}/{len(manifest)} matched expectations")
    if not MANUAL:
        scanned = len([m for m in manifest if m["expected"] != "REJECTED"])
        print(f"Type detection: {detected_ok}/{scanned} recognised automatically, {asked} asked the user, "
              f"{len(wrong_type)} detected as a different type")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
