import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

import fitz
import pytesseract
from docx import Document
from docxcompose.composer import Composer
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pdf2docx import Converter

APP_VERSION = os.getenv("APP_VERSION", "2.3.0")
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE_MB", "20")) * 1024 * 1024
MAX_FILES = int(os.getenv("MAX_FILES", "5"))
OCR_LANG = os.getenv("OCR_LANG", "eng+por")

app = FastAPI(
    title="PDF to Word",
    version=APP_VERSION,
    description="Proprietary PDF to Word conversion service with automatic analysis and OCR."
)

app.mount("/static", StaticFiles(directory="static"), name="static")


def safe_stem(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", stem).strip("-._")
    return stem[:100] or "converted-document"


def cleanup(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)


def is_pdf_signature(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.read(5) == b"%PDF-"
    except OSError:
        return False


def page_needs_ocr(page: fitz.Page) -> bool:
    text = page.get_text("text").strip()
    if len(text) >= 20:
        return False
    return bool(page.get_images(full=True)) or len(text) < 20


def ocr_page_text(page: fitz.Page) -> str:
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    image = pix.tobytes("png")
    return pytesseract.image_to_string(image, lang=OCR_LANG).strip()


def page_to_docx(pdf: fitz.Document, index: int, output_dir: Path) -> Path:
    page_pdf = fitz.open()
    try:
        page_pdf.insert_pdf(pdf, from_page=index, to_page=index)
        page_pdf_path = output_dir / f"page-{index:05d}.pdf"
        page_pdf.save(page_pdf_path)
    finally:
        page_pdf.close()

    page_docx = output_dir / f"page-{index:05d}.docx"
    converter = Converter(str(page_pdf_path))
    try:
        converter.convert(str(page_docx))
    finally:
        converter.close()
    return page_docx


def ocr_page_to_docx(page: fitz.Page, index: int, output_dir: Path) -> Path:
    page_docx = output_dir / f"page-{index:05d}.docx"
    document = Document()
    text = ocr_page_text(page)
    if text:
        for line in text.splitlines():
            line = line.strip()
            if line:
                document.add_paragraph(line)
    else:
        document.add_paragraph("[No text could be recognized on this page.]" )
    document.save(page_docx)
    return page_docx


def mixed_pdf_to_docx(pdf_path: Path, docx_path: Path, work_dir: Path) -> None:
    pdf = fitz.open(pdf_path)
    page_docs: list[Path] = []
    try:
        for index, page in enumerate(pdf):
            if page_needs_ocr(page):
                page_docx = ocr_page_to_docx(page, index, work_dir)
            else:
                page_docx = page_to_docx(pdf, index, work_dir)
            page_docs.append(page_docx)
    finally:
        pdf.close()

    if not page_docs:
        raise RuntimeError("The PDF contains no pages.")

    master = Document(str(page_docs[0]))
    composer = Composer(master)
    try:
        for page_docx in page_docs[1:]:
            composer.append(Document(str(page_docx)))
        composer.save(str(docx_path))
    finally:
        composer.reset()


def convert_single(pdf_path: Path, docx_path: Path, work_dir: Path) -> str:
    pdf = fitz.open(pdf_path)
    try:
        ocr_pages = [page_needs_ocr(page) for page in pdf]
    finally:
        pdf.close()

    if any(ocr_pages):
        mixed_pdf_to_docx(pdf_path, docx_path, work_dir)
        return "ocr" if all(ocr_pages) else "mixed"

    converter = Converter(str(pdf_path))
    try:
        converter.convert(str(docx_path))
    finally:
        converter.close()
    return "native"


async def save_upload(upload: UploadFile, target: Path) -> None:
    filename = upload.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail=f"{filename or 'Unnamed file'} is not a PDF.")

    total = 0
    with target.open("wb") as output:
        while chunk := await upload.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail=f"Each PDF must be smaller than {MAX_FILE_SIZE // (1024 * 1024)} MB."
                )
            output.write(chunk)
    await upload.close()

    if not is_pdf_signature(target):
        raise HTTPException(status_code=400, detail=f"{filename} is not a valid PDF file.")


async def analyze_file(upload: UploadFile, target: Path) -> dict:
    await save_upload(upload, target)
    pdf = fitz.open(target)
    try:
        ocr_pages = sum(1 for page in pdf if page_needs_ocr(page))
        pages = pdf.page_count
        mode = "ocr" if ocr_pages == pages else "mixed" if ocr_pages else "native"
        return {
            "filename": upload.filename,
            "pages": pages,
            "ocr_pages": ocr_pages,
            "mode": mode,
            "conversion": "OCR" if mode == "ocr" else "Native" if mode == "native" else "Hybrid"
        }
    finally:
        pdf.close()


@app.get("/")
async def home():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "pdf-to-word",
        "version": APP_VERSION,
        "ocr": True,
        "smart_analysis": True,
        "individual_downloads": True,
        "max_files": MAX_FILES,
        "max_file_size_mb": MAX_FILE_SIZE // (1024 * 1024)
    }


@app.post("/api/convert-info")
async def convert_info(files: list[UploadFile] = File(...)):
    if not files or len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Upload between 1 and {MAX_FILES} PDF files.")

    work_dir = tempfile.mkdtemp(prefix="pdf-to-word-info-")
    try:
        info = []
        for index, upload in enumerate(files):
            source = Path(work_dir) / f"input-{index}.pdf"
            info.append(await analyze_file(upload, source))
        return {"files": info}
    except HTTPException:
        raise
    finally:
        cleanup(work_dir)


@app.post("/api/convert")
async def convert_pdf(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...)
):
    if not files or len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Upload between 1 and {MAX_FILES} PDF files.")

    work_dir = tempfile.mkdtemp(prefix="pdf-to-word-v2-")
    results: list[tuple[str, Path, str]] = []

    try:
        for index, upload in enumerate(files):
            source = Path(work_dir) / f"input-{index}.pdf"
            await save_upload(upload, source)

            output = Path(work_dir) / f"{safe_stem(upload.filename or f'document-{index + 1}')}.docx"
            mode = convert_single(source, output, work_dir)
            if not output.exists():
                raise RuntimeError("DOCX file was not generated.")
            results.append((upload.filename or f"document-{index + 1}.pdf", output, mode))

        if len(results) == 1:
            _, output, _ = results[0]
            background_tasks.add_task(cleanup, work_dir)
            return FileResponse(
                path=output,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                filename=output.name,
                background=background_tasks
            )

        archive = Path(work_dir) / "pdf-to-word-converted.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for _, output, _ in results:
                bundle.write(output, arcname=output.name)

        background_tasks.add_task(cleanup, work_dir)
        return FileResponse(
            path=archive,
            media_type="application/zip",
            filename="pdf-to-word-converted.zip",
            background=background_tasks
        )

    except HTTPException:
        cleanup(work_dir)
        raise
    except Exception as exc:
        cleanup(work_dir)
        raise HTTPException(
            status_code=422,
            detail="The PDF could not be converted. Check the file or try a different PDF."
        ) from exc
