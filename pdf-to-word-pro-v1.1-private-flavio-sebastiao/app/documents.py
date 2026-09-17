import sqlite3
import time
import uuid
from pathlib import Path
import os

DB_PATH = Path(os.getenv("PLATFORM_DB_PATH", "/tmp/pdf_to_word_platform.sqlite3"))


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def init_documents_db():
    with _connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            source_filename TEXT,
            source_type TEXT NOT NULL DEFAULT 'docx',
            status TEXT NOT NULL DEFAULT 'draft',
            content_html TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_documents_user_updated ON documents(user_id, updated_at DESC);
        """)


def create_document(user_id, title, source_filename=None, source_type="docx", content_html=""):
    document_id = uuid.uuid4().hex
    now = time.time()
    with _connect() as db:
        db.execute(
            "INSERT INTO documents(id,user_id,title,source_filename,source_type,status,content_html,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (document_id, user_id, title[:255] or "Untitled document", source_filename, source_type[:32], "draft", content_html, now, now),
        )
    return get_document(user_id, document_id)


def get_document(user_id, document_id):
    with _connect() as db:
        row = db.execute(
            "SELECT id,title,source_filename,source_type,status,content_html,created_at,updated_at FROM documents WHERE id=? AND user_id=?",
            (document_id, user_id),
        ).fetchone()
    return dict(row) if row else None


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
            "UPDATE documents SET title=?,content_html=?,status=?,updated_at=? WHERE id=? AND user_id=?",
            (values["title"], values["content_html"], values["status"], time.time(), document_id, user_id),
        )
    return get_document(user_id, document_id)


def delete_document(user_id, document_id):
    with _connect() as db:
        cursor = db.execute("DELETE FROM documents WHERE id=? AND user_id=?", (document_id, user_id))
    return cursor.rowcount > 0
