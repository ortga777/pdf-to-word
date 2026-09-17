# PDF to Word

Professional PDF → Word (DOCX) conversion service.

**Product:** PDF to Word  
**Version:** 2.0.0  
**Status:** Private / Proprietary  
**Intellectual Property:** © 2026 FLÁVIO SEBASTIÃO. All rights reserved.

## V2 features

- PDF upload by button or drag and drop
- Up to 5 PDFs per conversion
- 20 MB limit per PDF
- PDF signature validation
- Native PDF → DOCX conversion with `pdf2docx`
- Automatic scanned-page detection
- OCR for scanned/image-based pages
- Mixed-document support through page analysis
- Single DOCX download for one PDF
- ZIP package for multiple PDFs
- Sanitized output filenames
- Temporary workspace cleanup
- Health endpoint with V2 metadata
- Docker deployment with Tesseract OCR

## Architecture

```text
Browser
   │
   ▼
FastAPI API
   │
   ├── PDF validation
   │
   ├── Page analysis ── native text ──► pdf2docx
   │                    scanned pages ─► Tesseract OCR
   │
   ▼
DOCX / ZIP
   │
   ▼
Temporary workspace cleanup
```

## Technology

- Python 3.12
- FastAPI
- PyMuPDF
- pdf2docx
- python-docx
- pytesseract
- Tesseract OCR
- HTML / CSS / JavaScript
- Docker

## Local development

```bash
python -m venv .venv
```

Activate the environment and install dependencies:

```bash
pip install -r requirements.txt
```

For OCR support, install Tesseract and the required language packs on the host. The Docker image installs English and Portuguese OCR data automatically.

Run:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

```text
http://localhost:8000
```

## Docker

Build:

```bash
docker build -t pdf-to-word-v2 .
```

Run:

```bash
docker run --rm -p 8000:8000 pdf-to-word-v2
```

## Environment

Optional settings:

```text
APP_VERSION=2.0.0
MAX_FILE_SIZE_MB=20
MAX_FILES=5
OCR_LANG=eng+por
PORT=8000
```

## API

### Health

`GET /health`

Returns service status, version, OCR availability and upload limits.

### Analyze

`POST /api/convert-info`

Multipart field:

```text
files
```

Returns page counts, OCR page counts and the selected processing mode for each PDF.

### Convert

`POST /api/convert`

Multipart field:

```text
files
```

One PDF returns a DOCX. Multiple PDFs return a ZIP containing the DOCX files.

## Privacy and security

Uploaded documents are processed in temporary directories and removed after processing. The application validates the PDF signature, limits upload size/count, sanitizes output filenames and does not maintain a permanent document database.

Production deployments should additionally use HTTPS, rate limiting, resource limits, conversion timeouts, monitoring, dependency updates and secret management.

## Important deployment note

V2 OCR requires a runtime with Tesseract OCR installed. A deployment that only runs the Python application without the Tesseract binary will not provide OCR functionality. The included Dockerfile is the reference runtime for V2 OCR.

## Intellectual property

Copyright © 2026 **FLÁVIO SEBASTIÃO**.

This software, source code, design, documentation, branding and associated original materials are proprietary.

No license is granted to copy, modify, redistribute, sublicense, publish, sell, or commercially exploit this software without prior written authorization from the owner.

Third-party dependencies remain subject to their respective licenses.

See `NOTICE` and `SECURITY.md`.
