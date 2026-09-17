import sqlite3
import time
from pathlib import Path
import os

DB_PATH = Path(os.getenv("PLATFORM_DB_PATH", "/tmp/pdf_to_word_platform.sqlite3"))


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_documents_db():
    # The platform database is initialized first by app.main_v24.
    # Keep this function idempotent and compatible with that canonical schema.
    with _connect() as db:
        db.execute("CREATE INDEX IF NOT EXISTS idx_documents_user_updated ON documents(user_id, updated_at DESC)")


def create_document(user_id, title, source_filename=None, source_type="docx", content_html=""):
    now = time.time()
    with _connect() as db:
        cursor = db.execute(
            "INSERT INTO documents(user_id,title,source_filename,source_type,status,editor_html,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (user_id, title[:255] or "Untitled document", source_filename, source_type[:32], "draft", content_html, now, now),
        )
        document_id = cursor.lastrowid
    return get_document(user_id, document_id)


def get_document(user_id, document_id):
    with _connect() as db:
        row = db.execute(
            "SELECT id,title,source_filename,source_type,status,editor_html,created_at,updated_at FROM documents WHERE id=? AND user_id=?",
            (document_id, user_id),
        ).fetchone()
    if not row:
        return None
    document = dict(row)
    document["content_html"] = document.pop("editor_html")
    return document


def list_documents(user_id, limit=100):
    limit = max(1, min(int(limit), 100))
    with _connect() as db:
        rows = db.execute(
            "SELECT id,title,source_filename,source_type,status,created_at,updated_at FROM documents WHERE user_id=? ORDER BY updated_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def update_document(user_id, document_id, title=None, content_html=None, status=None):
    current = get_document(user_id, document_id)
    if not current:
        return None
    values = {
        "title": current["title"] if title is None else title[:255] or "Untitled document",
        "content_html": current["content_html"] if content_html is None else content_html,
        "status": current["status"] if status is None else status[:32],
    }
    with _connect() as db:
        db.execute(
            "UPDATE documents SET title=?,editor_html=?,status=?,updated_at=? WHERE id=? AND user_id=?",
            (values["title"], values["content_html"], values["status"], time.time(), document_id, user_id),
        )
    return get_document(user_id, document_id)


def delete_document(user_id, document_id):
    with _connect() as db:
        cursor = db.execute("DELETE FROM documents WHERE id=? AND user_id=?", (document_id, user_id))
    return cursor.rowcount > 0
