import re

import fitz

from app.pdf_engine import inspect_page


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))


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
    try:
        for index, page in enumerate(pdf):
            text = page.get_text("text") or ""
            info = inspect_page(page)
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            headings = []
            for line in lines[:30]:
                if len(line) <= 120 and (line.isupper() or re.match(r"^(\d+(\.\d+)*|[A-Z])\.?\s+", line)):
                    headings.append(line)

            info.update({"page": index + 1, "headings": headings[:10]})
            pages.append(info)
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
        },
    }
