from pathlib import Path

import fitz

from app.intelligence import analyze_document
from app.pdf_engine import inspect_pdf


def make_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "V2.5 PDF Engine test document\nThis is selectable text.")
    document.save(path)
    document.close()


def make_text_with_image_pdf(path: Path) -> None:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Selectable text remains the primary content on this page.")
    pix = fitz.Pixmap(fitz.csRGB, (0, 0, 40, 40), False)
    pix.clear_with(255)
    page.insert_image(fitz.Rect(72, 110, 112, 150), pixmap=pix)
    document.save(path)
    document.close()


def test_preflight_detects_native_text_pdf(tmp_path):
    pdf_path = tmp_path / "native.pdf"
    make_pdf(pdf_path)

    report = inspect_pdf(pdf_path)

    assert report["page_count"] == 1
    assert report["ocr_pages"] == 0
    assert report["table_pages"] == 0
    assert report["pages"][0]["needs_ocr"] is False
    assert report["pages"][0]["words"] > 0


def test_image_does_not_force_ocr_when_text_is_selectable(tmp_path):
    pdf_path = tmp_path / "text-image.pdf"
    make_text_with_image_pdf(pdf_path)

    report = inspect_pdf(pdf_path)

    assert report["image_pages"] == 1
    assert report["ocr_pages"] == 0
    assert report["pages"][0]["needs_ocr"] is False


def test_intelligence_exposes_engine_metadata(tmp_path):
    pdf_path = tmp_path / "native.pdf"
    make_pdf(pdf_path)

    report = analyze_document(pdf_path)

    assert report["recommended_mode"] == "native"
    assert "columns_pages" in report
    assert "average_complexity" in report
    assert report["structure"]["lists_detected"] is False
