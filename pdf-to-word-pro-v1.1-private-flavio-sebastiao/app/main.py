import os
import re
import shutil
import tempfile
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pdf2docx import Converter

APP_VERSION = os.getenv("APP_VERSION", "1.1.0")
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE_MB", "20")) * 1024 * 1024

app = FastAPI(
    title="PDF to Word",
    version=APP_VERSION,
    description="Proprietary PDF to Word conversion service."
)

app.mount("/static", StaticFiles(directory="static"), name="static")


def safe_stem(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", stem).strip("-._")
    return stem[:100] or "converted-document"


def cleanup(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)


@app.get("/")
async def home():
    return FileResponse("static/index.html")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "pdf-to-word",
        "version": APP_VERSION
    }


@app.post("/api/convert")
async def convert_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):
    filename = file.filename or ""

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    work_dir = tempfile.mkdtemp(prefix="pdf-to-word-")
    pdf_path = Path(work_dir) / "input.pdf"
    docx_path = Path(work_dir) / "document.docx"

    try:
        total = 0

        with pdf_path.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)

                if total > MAX_FILE_SIZE:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds the {MAX_FILE_SIZE // (1024 * 1024)} MB limit."
                    )

                output.write(chunk)

        await file.close()

        converter = Converter(str(pdf_path))
        try:
            converter.convert(str(docx_path))
        finally:
            converter.close()

        if not docx_path.exists():
            raise RuntimeError("DOCX file was not generated.")

        output_name = f"{safe_stem(filename)}.docx"

        background_tasks.add_task(cleanup, work_dir)

        return FileResponse(
            path=docx_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=output_name,
            background=background_tasks
        )

    except HTTPException:
        cleanup(work_dir)
        raise

    except Exception as exc:
        cleanup(work_dir)
        raise HTTPException(
            status_code=422,
            detail=(
                "The PDF could not be converted. "
                "Scanned or image-only PDFs may require OCR."
            )
        ) from exc
