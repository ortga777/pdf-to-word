# Architecture

## V1.1

```text
User
  |
  v
Web UI
  |
  v
FastAPI
  |
  +--> temporary workspace
  |
  +--> pdf2docx
  |
  v
DOCX
  |
  v
HTTP download
  |
  v
temporary workspace removed
```

The core service is intentionally stateless: it does not require a database
for document history in V1.1.

## Design principles

1. Focus on PDF → Word.
2. Minimize persistent document data.
3. Keep conversion isolated from the presentation layer.
4. Keep secrets outside source control.
5. Make future scaling possible without redesigning the public workflow.
