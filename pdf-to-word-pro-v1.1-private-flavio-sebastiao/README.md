# PDF to Word

Professional PDF → Word (DOCX) conversion service.

**Product:** PDF to Word  
**Status:** Private / Proprietary  
**Intellectual Property:** © 2026 FLÁVIO SEBASTIÃO. All rights reserved.

## Overview

PDF to Word is a focused document-conversion product designed to convert PDF files into editable Microsoft Word documents (DOCX) through a clean, privacy-conscious web interface.

The project is intentionally focused on one core workflow: **PDF → DOCX**.

## Core features

- PDF upload by button or drag and drop
- PDF-only validation
- 20 MB upload limit
- Temporary server-side processing
- DOCX generation with `pdf2docx`
- Automatic download
- Sanitized output filenames
- Temporary-file cleanup
- Health endpoint
- Docker deployment
- No user account required in V1

## Architecture

```text
Browser
   │
   ▼
FastAPI API
   │
   ▼
Temporary workspace
   │
   ▼
PDF → DOCX conversion
   │
   ▼
DOCX response
   │
   ▼
Cleanup
```

## Technology

- Python
- FastAPI
- pdf2docx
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
docker build -t pdf-to-word .
```

Run:

```bash
docker run --rm -p 8000:8000 pdf-to-word
```

## API

### Health

`GET /health`

Example:

```json
{
  "status": "ok",
  "service": "pdf-to-word",
  "version": "1.1.0"
}
```

### Convert

`POST /api/convert`

Multipart field:

```text
file
```

Returns a DOCX file on successful conversion.

## Privacy

Uploaded documents are processed temporarily. The application does not intentionally retain converted documents as a permanent document database in V1.

Production deployments should also configure:

- HTTPS
- resource limits
- rate limiting
- conversion timeouts
- dependency updates
- monitoring
- secret management

## Known limitation

Scanned/image-only PDFs may require OCR. OCR is planned for a future release.

## Repository security

This repository is intended to remain **private**.

Never commit:

- API keys
- passwords
- access tokens
- private certificates
- production `.env` files
- server credentials
- user documents

## Intellectual property

Copyright © 2026 **FLÁVIO SEBASTIÃO**.

This software, source code, design, documentation, branding and associated original materials are proprietary.

No license is granted to copy, modify, redistribute, sublicense, publish, sell, or commercially exploit this software without prior written authorization from the owner.

Third-party dependencies remain subject to their respective licenses.

See `NOTICE` and `SECURITY.md`.

## Roadmap

- OCR for scanned PDFs
- improved layout preservation
- large-file processing
- conversion progress
- multiple-file conversion
- accounts and history
- usage limits
- analytics
- billing
- public API
- background workers
- automated tests
- CI/CD improvements
