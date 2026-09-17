"""DOCX layout helpers used by the V2.5 conversion engine."""

from __future__ import annotations

from pathlib import Path

import fitz
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Mm

_PT_TO_MM = 25.4 / 72.0


def _mm(value: float) -> int:
    return max(1, int(round(float(value) * _PT_TO_MM)))


def apply_pdf_page_geometry(document: Document, page) -> None:
    """Apply PDF page dimensions and orientation to every section in a page DOCX."""
    rect = page.rect
    width_mm = _mm(rect.width)
    height_mm = _mm(rect.height)
    landscape = rect.width > rect.height
    for section in document.sections:
        section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
        section.page_width = Mm(width_mm)
        section.page_height = Mm(height_mm)
        # Keep PDF-like usable space while leaving room for Word's layout engine.
        margin = Mm(min(20, max(8, min(width_mm, height_mm) * 0.04)))
        section.top_margin = margin
        section.bottom_margin = margin
        section.left_margin = margin
        section.right_margin = margin


def apply_pdf_page_geometry_to_docx(docx_path: Path, page) -> None:
    document = Document(str(docx_path))
    apply_pdf_page_geometry(document, page)
    document.save(str(docx_path))


def validate_docx(path: Path) -> None:
    """Reject missing, empty, malformed or structurally invalid DOCX output."""
    if not path.exists() or path.stat().st_size < 512:
        raise RuntimeError("DOCX output is missing or empty.")
    with path.open("rb") as handle:
        if handle.read(2) != b"PK":
            raise RuntimeError("DOCX output is not a valid Office package.")
    document = Document(str(path))
    if not document.paragraphs and not document.tables:
        raise RuntimeError("DOCX output contains no readable document content.")


def pdf_page_count(path: Path) -> int:
    pdf = fitz.open(path)
    try:
        return pdf.page_count
    finally:
        pdf.close()
