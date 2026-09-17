import os
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from time import monotonic

import fitz
import pytesseract
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Inches
from docxcompose.composer import Composer
from fastapi import BackgroundTasks, Cookie, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pdf2docx import Converter
from pydantic import BaseModel, Field

from app.documents import create_document, delete_document, get_document, init_documents_db, list_documents, update_document
from app.intelligence import analyze_document
from app.pdf_engine import inspect_page
from app.platform import (
    RATE_LIMIT_PER_MINUTE,
    SESSION_TTL,
    add_history,
    authenticate,
    authenticate_api_key,
    create_api_key,
    create_session,
    create_user,
    get_user_from_session,
    init_platform_db,
    list_api_keys,
    list_history,
    platform_status,
    revoke_api_key,
    revoke_session,
)

APP_VERSION = os.getenv("APP_VERSION", "2.4.0")
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE_MB", "20")) * 1024 * 1024
MAX_FILES = int(os.getenv("MAX_FILES", "5"))
OCR_LANG = os.getenv("OCR_LANG", "eng+por")
SESSION_COOKIE = "ptw_session"
_RATE = {}

app = FastAPI(title="PDF to Word Professional Platform", version=APP_VERSION, description="Professional PDF to Word conversion platform with OCR, document intelligence, workspace and API foundations.")
app.mount("/static", StaticFiles(directory="static"), name="static")
init_platform_db()
init_documents_db()

class RegisterPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class LoginPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class ApiKeyPayload(BaseModel):
    name: str = Field(default="API key", min_length=1, max_length=80)

class DocumentCreatePayload(BaseModel):
    title: str = Field(default="Untitled document", min_length=1, max_length=255)
    source_filename: str | None = Field(default=None, max_length=255)
    source_type: str = Field(default="docx", min_length=1, max_length=32)
    content_html: str = Field(default="", max_length=2_000_000)

class DocumentUpdatePayload(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    content_html: str | None = Field(default=None, max_length=2_000_000)
    status: str | None = Field(default=None, max_length=32)

def safe_stem(filename):
    stem = re.sub(r"[^a-zA-Z0-9._-]+", "-", Path(filename).stem).strip("-._")
    return stem[:100] or "converted-document"

def cleanup(path):
    shutil.rmtree(path, ignore_errors=True)

def is_pdf_signature(path):
    try:
        with path.open("rb") as handle:
            return handle.read(5) == b"%PDF-"
    except OSError:
        return False

def page_needs_ocr(page):
    return bool(inspect_page(page)["needs_ocr"])

def ocr_page_text(page):
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    return pytesseract.image_to_string(pix.tobytes("png"), lang=OCR_LANG).strip()

def _apply_page_geometry(document, page):
    geometry = inspect_page(page)["geometry"]
    width = max(float(geometry["width"]) / 72, 1.0)
    height = max(float(geometry["height"]) / 72, 1.0)
    section = document.sections[0]
    section.page_width = Inches(width)
    section.page_height = Inches(height)
    section.orientation = WD_ORIENT.LANDSCAPE if geometry["orientation"] == "landscape" else WD_ORIENT.PORTRAIT

def _validate_docx(path):
    if not path.exists() or path.stat().st_size < 512:
        raise RuntimeError("DOCX output is empty or incomplete.")
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise RuntimeError("DOCX package is invalid.")
        Document(str(path))
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise RuntimeError("DOCX output could not be validated.") from exc

def page_to_docx(pdf, index, output_dir):
    one = fitz.open()
    try:
        one.insert_pdf(pdf, from_page=index, to_page=index)
        page_pdf = output_dir / f"page-{index:05d}.pdf"
        one.save(page_pdf)
    finally:
        one.close()
    page_docx = output_dir / f"page-{index:05d}.docx"
    converter = Converter(str(page_pdf))
    try:
        converter.convert(str(page_docx))
    finally:
        converter.close()
    return page_docx

def ocr_page_to_docx(page, index, output_dir):
    output = output_dir / f"page-{index:05d}.docx"
    document = Document()
    _apply_page_geometry(document, page)
    text = ocr_page_text(page)
    for line in text.splitlines():
        if line.strip():
            document.add_paragraph(line.strip())
    if not text:
        document.add_paragraph("[No text could be recognized on this page.]")
    document.save(output)
    _validate_docx(output)
    return output

def mixed_pdf_to_docx(pdf_path, docx_path, work_dir):
    pdf = fitz.open(pdf_path)
    page_docs = []
    modes = []
    try:
        for index, page in enumerate(pdf):
            if page_needs_ocr(page):
                page_docs.append(ocr_page_to_docx(page, index, work_dir))
                modes.append("ocr")
                continue
            try:
                page_docx = page_to_docx(pdf, index, work_dir)
                _validate_docx(page_docx)
                native_document = Document(str(page_docx))
                _apply_page_geometry(native_document, page)
                native_document.save(page_docx)
                _validate_docx(page_docx)
                page_docs.append(page_docx)
                modes.append("native")
            except Exception:
                page_docs.append(ocr_page_to_docx(page, index, work_dir))
                modes.append("ocr-fallback")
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
    _validate_docx(docx_path)
    return modes

def convert_single(pdf_path, docx_path, work_dir):
    pdf = fitz.open(pdf_path)
    try:
        flags = [page_needs_ocr(page) for page in pdf]
    finally:
        pdf.close()
    if any(flags):
        modes = mixed_pdf_to_docx(pdf_path, docx_path, work_dir)
        return "ocr" if all(mode == "ocr" for mode in modes) else "mixed"
    converter = Converter(str(pdf_path))
    try:
        try:
            converter.convert(str(docx_path))
            _validate_docx(docx_path)
            return "native"
        except Exception:
            converter.close()
            modes = mixed_pdf_to_docx(pdf_path, docx_path, work_dir)
            return "mixed" if any(mode != "native" for mode in modes) else "native"
    finally:
        try:
            converter.close()
        except Exception:
            pass

async def save_upload(upload, target):
    filename = upload.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, f"{filename or 'Unnamed file'} is not a PDF.")
    total = 0
    with target.open("wb") as output:
        while chunk := await upload.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_FILE_SIZE:
                raise HTTPException(413, f"Each PDF must be smaller than {MAX_FILE_SIZE // (1024 * 1024)} MB.")
            output.write(chunk)
    await upload.close()
    if not is_pdf_signature(target):
        raise HTTPException(400, f"{filename} is not a valid PDF file.")

async def analyze_file(upload, target):
    await save_upload(upload, target)
    pdf = fitz.open(target)
    try:
        pages = pdf.page_count
        preflight = [inspect_page(page) for page in pdf]
    finally:
        pdf.close()
    ocr_pages = sum(page["needs_ocr"] for page in preflight)
    mode = "ocr" if ocr_pages == pages else "mixed" if ocr_pages else "native"
    return {"filename": upload.filename, "pages": pages, "ocr_pages": ocr_pages, "mode": mode, "conversion": "OCR" if mode == "ocr" else "Native" if mode == "native" else "Hybrid", "intelligence": analyze_document(target)}

def current_user(session, api_key):
    return get_user_from_session(session) or authenticate_api_key(api_key)

def require_user(session, api_key=None):
    user = current_user(session, api_key)
    if not user:
        raise HTTPException(401, "Authentication required.")
    return user

def rate_limit(request):
    key = request.client.host if request.client else "unknown"
    now = monotonic()
    values = [stamp for stamp in _RATE.get(key, []) if now - stamp < 60]
    if len(values) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(429, "Rate limit exceeded. Try again in a minute.")
    values.append(now)
    _RATE[key] = values

@app.get("/")
async def home():
    return FileResponse("static/index.html")

@app.get("/health")
async def health():
    return {"status": "ok", "service": "pdf-to-word", "version": APP_VERSION, "ocr": True, "smart_analysis": True, "document_intelligence": True, "individual_downloads": True, "workspace": True, "api": True, "enterprise_foundation": True, "documents": True, "max_files": MAX_FILES, "max_file_size_mb": MAX_FILE_SIZE // (1024 * 1024), "platform": platform_status()}

@app.get("/api/platform")
async def platform_info():
    return {"version": APP_VERSION, "features": {"conversion_engine": True, "ocr_pro": True, "document_intelligence": True, "workspace": True, "cloud_foundation": True, "rest_api": True, "enterprise_foundation": True, "user_documents": True}, "platform": platform_status()}

@app.post("/api/auth/register")
async def register(payload: RegisterPayload, response: Response):
    try:
        user_id, email = create_user(payload.email, payload.password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    response.set_cookie(SESSION_COOKIE, create_session(user_id), httponly=True, samesite="lax", secure=os.getenv("COOKIE_SECURE", "1") == "1", max_age=SESSION_TTL)
    return {"user": {"id": user_id, "email": email, "role": "user"}}

@app.post("/api/auth/login")
async def login(payload: LoginPayload, response: Response):
    user = authenticate(payload.email, payload.password)
    if not user:
        raise HTTPException(401, "Invalid email or password.")
    response.set_cookie(SESSION_COOKIE, create_session(user["id"]), httponly=True, samesite="lax", secure=os.getenv("COOKIE_SECURE", "1") == "1", max_age=SESSION_TTL)
    return {"user": {"id": user["id"], "email": user["email"], "role": user["role"]}}

@app.post("/api/auth/logout")
async def logout(response: Response, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    revoke_session(session)
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "ok"}

@app.get("/api/auth/me")
async def me(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = current_user(session, x_api_key)
    return {"authenticated": bool(user), "user": ({"id": user["id"], "email": user["email"], "role": user["role"]} if user else None)}

@app.get("/api/workspace/history")
async def history(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    return {"items": list_history(require_user(session, x_api_key)["id"])}

@app.get("/api/workspace/recent")
async def recent(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    return {"items": list_history(require_user(session, x_api_key)["id"], 10)}

@app.get("/api/documents")
async def documents(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    return {"items": list_documents(require_user(session, x_api_key)["id"])}

@app.post("/api/documents")
async def create_document_endpoint(payload: DocumentCreatePayload, session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    return {"document": create_document(user["id"], payload.title, payload.source_filename, payload.source_type, payload.content_html)}

@app.get("/api/documents/{document_id}")
async def get_document_endpoint(document_id: str, session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    document = get_document(user["id"], document_id)
    if not document:
        raise HTTPException(404, "Document not found.")
    return {"document": document}

@app.patch("/api/documents/{document_id}")
async def update_document_endpoint(document_id: str, payload: DocumentUpdatePayload, session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    document = update_document(user["id"], document_id, payload.title, payload.content_html, payload.status)
    if not document:
        raise HTTPException(404, "Document not found.")
    return {"document": document}

@app.delete("/api/documents/{document_id}")
async def delete_document_endpoint(document_id: str, session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    if not delete_document(user["id"], document_id):
        raise HTTPException(404, "Document not found.")
    return {"status": "deleted", "id": document_id}

@app.post("/api/keys")
async def issue_key(payload: ApiKeyPayload, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    user_id = require_user(session)["id"]
    key_id, raw = create_api_key(user_id, payload.name)
    return {"id": key_id, "name": payload.name, "key": raw, "warning": "Store this key securely. It will not be shown again."}

@app.get("/api/keys")
async def keys(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    return {"items": list_api_keys(require_user(session)["id"])}

@app.delete("/api/keys/{key_id}")
async def revoke_key(key_id: int, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    revoke_api_key(require_user(session)["id"], key_id)
    return {"status": "revoked", "id": key_id}

@app.post("/api/analyze")
async def analyze_endpoint(request: Request, file: UploadFile = File(...)):
    rate_limit(request)
    work = tempfile.mkdtemp(prefix="ptw-analyze-")
    try:
        return await analyze_file(file, Path(work) / "input.pdf")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "The PDF could not be analyzed.") from exc
    finally:
        cleanup(work)

@app.post("/api/convert-info")
async def convert_info(request: Request, files: list[UploadFile] = File(...)):
    rate_limit(request)
    if not files or len(files) > MAX_FILES:
        raise HTTPException(400, f"Upload between 1 and {MAX_FILES} PDF files.")
    work = tempfile.mkdtemp(prefix="ptw-info-")
    try:
        return {"files": [await analyze_file(file, Path(work) / f"input-{index}.pdf") for index, file in enumerate(files)]}
    finally:
        cleanup(work)

@app.post("/api/convert")
async def convert_pdf(request: Request, background_tasks: BackgroundTasks, files: list[UploadFile] = File(...), session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    rate_limit(request)
    if not files or len(files) > MAX_FILES:
        raise HTTPException(400, f"Upload between 1 and {MAX_FILES} PDF files.")
    user = current_user(session, x_api_key)
    work = tempfile.mkdtemp(prefix="ptw-v2.5-")
    results = []
    try:
        for index, upload in enumerate(files):
            source = Path(work) / f"input-{index}.pdf"
            await save_upload(upload, source)
            output = Path(work) / f"{safe_stem(upload.filename or f'document-{index + 1}')}.docx"
            mode = convert_single(source, output, work)
            pdf = fitz.open(source)
            pages = pdf.page_count
            pdf.close()
            _validate_docx(output)
            name = upload.filename or f"document-{index + 1}.pdf"
            results.append((name, output, mode, pages))
            add_history(user["id"] if user else None, name, pages, mode, "completed")
        background_tasks.add_task(cleanup, work)
        if len(results) == 1:
            output = results[0][1]
            return FileResponse(output, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", filename=output.name, background=background_tasks)
        archive = Path(work) / "pdf-to-word-converted.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for _, output, _, _ in results:
                bundle.write(output, arcname=output.name)
        return FileResponse(archive, media_type="application/zip", filename=archive.name, background=background_tasks)
    except HTTPException:
        cleanup(work)
        raise
    except Exception as exc:
        cleanup(work)
        raise HTTPException(422, "The PDF could not be converted. Check the file or try a different PDF.") from exc
