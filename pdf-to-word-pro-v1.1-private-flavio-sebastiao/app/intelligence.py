import re

import fitz


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text, flags=re.UNICODE))


def analyze_document(pdf_path):
    """Return lightweight, dependency-free document intelligence metadata."""
    pdf = fitz.open(pdf_path)
    pages = []
    total_words = 0
    total_images = 0
    total_blocks = 0
    table_pages = 0
    try:
        for index, page in enumerate(pdf):
            text = page.get_text("text") or ""
            blocks = page.get_text("blocks") or []
            images = page.get_images(full=True) or []
            total_images += len(images)
            total_blocks += len(blocks)
            total_words += _word_count(text)

            headings = []
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            for line in lines[:30]:
                if len(line) <= 120 and (line.isupper() or re.match(r"^(\d+(\.\d+)*|[A-Z])\.?\s+", line)):
                    headings.append(line)

            table_count = 0
            try:
                finder = page.find_tables()
                table_count = len(finder.tables) if finder else 0
            except Exception:
                table_count = 0
            if table_count:
                table_pages += 1

            pages.append({
                "page": index + 1,
                "characters": len(text),
                "words": _word_count(text),
                "images": len(images),
                "blocks": len(blocks),
                "headings": headings[:10],
                "tables": table_count,
                "needs_ocr": len(text.strip()) < 20,
            })
    finally:
        pdf.close()

    return {
        "pages": pages,
        "page_count": len(pages),
        "word_count": total_words,
        "image_count": total_images,
        "text_blocks": total_blocks,
        "table_pages": table_pages,
        "has_tables": table_pages > 0,
        "has_images": total_images > 0,
        "structure": {
            "headings": sum(len(page["headings"]) for page in pages),
            "lists_detected": False,
            "tables_detected": table_pages > 0,
            "images_detected": total_images > 0,
        },
    }
