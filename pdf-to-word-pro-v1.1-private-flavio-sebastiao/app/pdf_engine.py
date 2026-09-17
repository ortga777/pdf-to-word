"""PDF preflight and page-routing helpers for the V2.5 conversion engine."""

from __future__ import annotations

import re
from collections import Counter

import fitz

_LIST_RE = re.compile(r"^(?:[-*•▪◦]|\d+[.)]|[A-Za-z][.)])\s+")


def _column_count(blocks: list[tuple]) -> int:
    """Estimate text columns from block x positions without OCR or ML."""
    xs = sorted({round(float(block[0]), -1) for block in blocks if len(block) >= 4})
    if len(xs) < 2:
        return 1
    groups = []
    for x in xs:
        if not groups or x - groups[-1][-1] > 45:
            groups.append([x])
        else:
            groups[-1].append(x)
    return min(max(len(groups), 1), 4)


def _table_count(page) -> int:
    """Detect tables when the installed PyMuPDF build supports table finding."""
    try:
        finder = page.find_tables()
        return len(finder.tables) if finder else 0
    except Exception:
        return 0


def _page_size_name(width: float, height: float) -> str:
    """Classify common page sizes while keeping custom sizes explicit."""
    long_side, short_side = sorted((width, height), reverse=True)
    known = {
        "A4": (595, 842),
        "A3": (842, 1191),
        "A5": (420, 595),
        "Letter": (612, 792),
        "Legal": (612, 1008),
    }
    for name, (known_long, known_short) in known.items():
        if abs(long_side - known_long) <= 12 and abs(short_side - known_short) <= 12:
            return name
    return "custom"


def _page_geometry(page) -> dict:
    """Expose geometry so conversion can preserve page orientation and size."""
    rect = page.rect
    width = round(float(rect.width), 2)
    height = round(float(rect.height), 2)
    orientation = "landscape" if width > height else "portrait" if height > width else "square"
    return {
        "width": width,
        "height": height,
        "orientation": orientation,
        "rotation": int(page.rotation or 0),
        "size": _page_size_name(width, height),
    }


def inspect_page(page) -> dict:
    text = (page.get_text("text") or "").strip()
    words = page.get_text("words") or []
    blocks = page.get_text("blocks") or []
    images = page.get_images(full=True) or []
    drawings = page.get_drawings() or []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    list_items = sum(bool(_LIST_RE.match(line)) for line in lines)
    tables = _table_count(page)
    columns = _column_count(blocks)
    geometry = _page_geometry(page)

    font_sizes = []
    try:
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    size = float(span.get("size", 0))
                    if size > 0:
                        font_sizes.append(size)
    except Exception:
        font_sizes = []

    dominant_font = round(Counter(round(size, 1) for size in font_sizes).most_common(1)[0][0], 1) if font_sizes else None
    max_font = round(max(font_sizes), 1) if font_sizes else None
    page_area = max(float(page.rect.width * page.rect.height), 1.0)
    image_area = 0.0
    for image in images:
        try:
            rects = page.get_image_rects(image[0])
            image_area += sum(float(rect.width * rect.height) for rect in rects)
        except Exception:
            continue

    image_coverage = min(image_area / page_area, 1.0)
    needs_ocr = len(text) < 20 or (not words and image_coverage >= 0.08)
    image_heavy = image_coverage >= 0.35
    complexity = min(
        100,
        len(blocks) * 2
        + len(images) * 5
        + len(drawings)
        + tables * 10
        + max(0, columns - 1) * 12
        + (10 if image_heavy else 0),
    )

    return {
        "characters": len(text),
        "words": len(words),
        "images": len(images),
        "blocks": len(blocks),
        "drawings": len(drawings),
        "lists": list_items,
        "tables": tables,
        "columns": columns,
        "image_coverage": round(image_coverage, 4),
        "dominant_font_size": dominant_font,
        "max_font_size": max_font,
        "needs_ocr": needs_ocr,
        "complexity": complexity,
        "geometry": geometry,
        "layout": {
            "has_tables": tables > 0,
            "has_images": len(images) > 0,
            "has_lists": list_items > 0,
            "has_columns": columns > 1,
            "image_heavy": image_heavy,
        },
    }


def inspect_pdf(pdf_path) -> dict:
    """Run a fast preflight pass used to choose a conversion strategy."""
    pdf = fitz.open(pdf_path)
    pages = []
    try:
        encrypted = bool(pdf.is_encrypted)
        if encrypted and not pdf.is_pdf:
            raise ValueError("Unsupported encrypted PDF")
        for number, page in enumerate(pdf, start=1):
            info = inspect_page(page)
            info["page"] = number
            pages.append(info)
        orientations = Counter(page["geometry"]["orientation"] for page in pages)
        sizes = Counter(page["geometry"]["size"] for page in pages)
        return {
            "page_count": len(pages),
            "encrypted": encrypted,
            "ocr_pages": sum(page["needs_ocr"] for page in pages),
            "image_pages": sum(page["images"] > 0 for page in pages),
            "table_pages": sum(page["tables"] > 0 for page in pages),
            "columns_pages": sum(page["columns"] > 1 for page in pages),
            "list_pages": sum(page["lists"] > 0 for page in pages),
            "mixed_orientation": len(orientations) > 1,
            "orientations": dict(orientations),
            "page_sizes": dict(sizes),
            "mixed_page_sizes": len(sizes) > 1,
            "complexity": round(sum(page["complexity"] for page in pages) / len(pages), 1) if pages else 0,
            "pages": pages,
        }
    finally:
        pdf.close()
