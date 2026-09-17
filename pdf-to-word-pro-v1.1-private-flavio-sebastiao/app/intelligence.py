import re

import fitz

from app.pdf_engine import inspect_page


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))


def _edge_text(lines: list[str], top: bool) -> list[str]:
    """Return short repeated-looking lines near the top or bottom of a page."""
    if not lines:
        return []
    candidates = lines[:4] if top else lines[-4:]
    return [line for line in candidates if 2 <= len(line) <= 140]


def _font_profile(page) -> dict:
    sizes = []
    families = []
    try:
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("size"):
                        sizes.append(float(span["size"]))
                    if span.get("font"):
                        families.append(str(span["font"]))
    except Exception:
        pass
    unique = sorted(set(families))
    return {
        "min_size": round(min(sizes), 1) if sizes else None,
        "max_size": round(max(sizes), 1) if sizes else None,
        "font_families": unique[:12],
        "font_family_count": len(unique),
    }


def analyze_document(pdf_path):
    """Return lightweight document intelligence metadata for conversion planning."""
    pdf = fitz.open(pdf_path)
    pages = []
    total_words = 0
    total_images = 0
    total_blocks = 0
    table_pages = 0
    total_lists = 0
    columns_pages = 0
    complexity_total = 0
    orientations = {}
    header_candidates = []
    footer_candidates = []
    try:
        for index, page in enumerate(pdf):
            text = page.get_text("text") or ""
            info = inspect_page(page)
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            headings = []
            for line in lines[:30]:
                if len(line) <= 120 and (line.isupper() or re.match(r"^(\d+(\.\d+)*|[A-Z])\.?\s+", line)):
                    headings.append(line)

            edge_top = _edge_text(lines, True)
            edge_bottom = _edge_text(lines, False)
            font_profile = _font_profile(page)
            geometry = info["geometry"]
            orientations[geometry["orientation"]] = orientations.get(geometry["orientation"], 0) + 1

            info.update({
                "page": index + 1,
                "headings": headings[:10],
                "header_candidates": edge_top,
                "footer_candidates": edge_bottom,
                "font_profile": font_profile,
            })
            pages.append(info)
            header_candidates.extend(edge_top)
            footer_candidates.extend(edge_bottom)
            total_words += _word_count(text)
            total_images += info["images"]
            total_blocks += info["blocks"]
            total_lists += info["lists"]
            columns_pages += info["columns"] > 1
            complexity_total += info["complexity"]
            if info["tables"]:
                table_pages += 1
    finally:
        pdf.close()

    page_count = len(pages)
    ocr_pages = sum(page["needs_ocr"] for page in pages)
    repeated_headers = sorted({value for value in header_candidates if header_candidates.count(value) >= 2})
    repeated_footers = sorted({value for value in footer_candidates if footer_candidates.count(value) >= 2})
    return {
        "pages": pages,
        "page_count": page_count,
        "word_count": total_words,
        "image_count": total_images,
        "text_blocks": total_blocks,
        "table_pages": table_pages,
        "has_tables": table_pages > 0,
        "has_images": total_images > 0,
        "ocr_pages": ocr_pages,
        "columns_pages": columns_pages,
        "average_complexity": round(complexity_total / page_count, 1) if page_count else 0,
        "recommended_mode": "ocr" if ocr_pages == page_count and page_count else "mixed" if ocr_pages else "native",
        "orientation_profile": orientations,
        "mixed_orientation": len(orientations) > 1,
        "repeated_headers": repeated_headers[:10],
        "repeated_footers": repeated_footers[:10],
        "header_footer_detection": bool(repeated_headers or repeated_footers),
        "layout_profile": {
            "tables": table_pages > 0,
            "images": total_images > 0,
            "lists": total_lists > 0,
            "columns": columns_pages > 0,
            "complex": (complexity_total / page_count) >= 50 if page_count else False,
        },
        "structure": {
            "headings": sum(len(page["headings"]) for page in pages),
            "lists_detected": total_lists > 0,
            "tables_detected": table_pages > 0,
            "images_detected": total_images > 0,
            "columns_detected": columns_pages > 0,
            "headers_detected": bool(repeated_headers),
            "footers_detected": bool(repeated_footers),
        },
    }
