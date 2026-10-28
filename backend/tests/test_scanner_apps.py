"""Genuine documents processed by phone scanner apps or WhatsApp must not look tampered."""
import io
from datetime import date

from PIL import Image, ImageDraw

from app import forensics
from app.analysis import analyse
from app.models import DocumentType
from tools.generate_test_documents import id_card, make_id, scanner_filter, spaced, whatsapp

GENUINE = id_card(spaced(make_id("910725")), "TESTPERSON", "THABO SAMPLE", "M", "25 JUL 1991")


def jpeg(img, quality, software=None) -> bytes:
    exif = Image.Exif()
    if software:
        exif[305] = software
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, exif=exif.tobytes() if software else b"")
    return buf.getvalue()


def penalties(data, fake_ocr):
    r = analyse(data, DocumentType.SA_ID, today=date(2026, 10, 27))
    return {f.id: f for f in r.findings if f.points > 0}, r


def test_jpeg_quality_estimate():
    for q in (60, 75, 92):
        est = forensics.jpeg_quality(Image.open(io.BytesIO(jpeg(GENUINE, q))))
        assert abs(est - q) <= 2


def test_scanner_app_photo_is_not_penalised(fake_ocr):
    fake_ocr["text"] = ""  # image checks only
    for software in ("CamScanner", "Adobe Scan", "Microsoft Lens", None):
        found, r = penalties(jpeg(scanner_filter(GENUINE), 80, software), fake_ocr)
        assert "ela" not in found and "q_glare" not in found and "meta_software" not in found, software
        assert next(f for f in r.findings if f.id == "ela").title == "Photo was processed by an app"


def test_whatsapp_forwarded_photo_is_not_penalised(fake_ocr):
    fake_ocr["text"] = ""
    found, _ = penalties(jpeg(whatsapp(GENUINE), 60), fake_ocr)
    assert "ela" not in found


def test_untouched_photo_still_gets_full_ela(fake_ocr):
    fake_ocr["text"] = ""
    _, r = penalties(jpeg(GENUINE, 92), fake_ocr)
    assert next(f for f in r.findings if f.id == "ela").title == "No strong signs of local editing"


def test_real_glare_patch_is_detected():
    img = GENUINE.copy()
    ImageDraw.Draw(img).ellipse((900, 250, 1250, 520), fill=(255, 255, 255))
    assert forensics.measure_quality(img).glare_ratio > 0.015
    assert forensics.measure_quality(GENUINE).glare_ratio < 0.015


def test_whitened_scan_background_is_not_glare():
    assert forensics.measure_quality(scanner_filter(GENUINE)).glare_ratio == 0.0
