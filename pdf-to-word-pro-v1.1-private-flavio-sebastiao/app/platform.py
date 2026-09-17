import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(os.getenv("PLATFORM_DB_PATH", "/tmp/pdf_to_word_platform.sqlite3"))
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "86400"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ALGORITHM = "HS256"


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_platform_db():
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at REAL NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                key_hash TEXT UNIQUE NOT NULL,
                key_prefix TEXT NOT NULL,
                created_at REAL NOT NULL,
                last_used_at REAL,
                revoked_at REAL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS conversion_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                filename TEXT NOT NULL,
                pages INTEGER NOT NULL DEFAULT 0,
                mode TEXT NOT NULL DEFAULT 'native',
                status TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
            );
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                source_filename TEXT,
                source_type TEXT NOT NULL DEFAULT 'docx',
                status TEXT NOT NULL DEFAULT 'draft',
                editor_html TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_history_user_created ON conversion_history(user_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_documents_user_updated ON documents(user_id, updated_at DESC);
            """
        )


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        _, salt_hex, digest_hex = encoded.split("$", 2)
        candidate = _password_hash(password, bytes.fromhex(salt_hex)).split("$", 2)[2]
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


def create_user(email: str, password: str):
    email = email.strip().lower()
    if not email or "@" not in email:
        raise ValueError("A valid email address is required.")
    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")
    try:
        with _connect() as db:
            cursor = db.execute("INSERT INTO users(email, password_hash, created_at) VALUES(?,?,?)", (email, _password_hash(password), time.time()))
            return cursor.lastrowid, email
    except sqlite3.IntegrityError as exc:
        raise ValueError("An account with this email already exists.") from exc


def authenticate(email: str, password: str):
    with _connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        return None
    return dict(user)


def _jwt_secret():
    global JWT_SECRET
    if not JWT_SECRET:
        JWT_SECRET = secrets.token_urlsafe(48)
    return JWT_SECRET.encode("utf-8")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _jwt_encode(payload: dict) -> str:
    header = {"alg": JWT_ALGORITHM, "typ": "JWT"}
    encoded_header = _b64(json.dumps(header, separators=(",", ":"), sort_keys=True).encode())
    encoded_payload = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    signature = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
    return f"{encoded_header}.{encoded_payload}.{_b64(signature)}"


def _jwt_decode(token: str):
    try:
        header_b64, payload_b64, signature_b64 = token.split(".", 2)
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected = hmac.new(_jwt_secret(), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(signature_b64)):
            return None
        header = json.loads(_unb64(header_b64).decode("utf-8"))
        payload = json.loads(_unb64(payload_b64).decode("utf-8"))
        if header.get("alg") != JWT_ALGORITHM or header.get("typ") != "JWT":
            return None
        if int(payload.get("exp", 0)) <= int(time.time()) or payload.get("type") != "access":
            return None
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def create_session(user_id: int) -> str:
    now = int(time.time())
    with _connect() as db:
        user = db.execute("SELECT id, role FROM users WHERE id=?", (user_id,)).fetchone()
        if not user:
            raise ValueError("User account not found.")
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    token = _jwt_encode({"sub": str(user_id), "role": user["role"], "type": "access", "iat": now, "exp": now + SESSION_TTL, "jti": secrets.token_urlsafe(18)})
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connect() as db:
        db.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)", (digest, user_id, now + SESSION_TTL, now))
    return token


def get_user_from_session(token: str | None):
    if not token:
        return None
    payload = _jwt_decode(token)
    if not payload:
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connect() as db:
        row = db.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.user_id=? AND s.expires_at>?", (digest, user_id, time.time())).fetchone()
    return dict(row) if row else None


def revoke_session(token: str | None):
    if not token:
        return
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash=?", (digest,))


def create_api_key(user_id: int, name: str):
    raw = "ptw_" + secrets.token_urlsafe(30)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with _connect() as db:
        cursor = db.execute("INSERT INTO api_keys(user_id,name,key_hash,key_prefix,created_at) VALUES(?,?,?,?,?)", (user_id, name.strip()[:80] or "Default key", digest, raw[:12], time.time()))
        return cursor.lastrowid, raw


def authenticate_api_key(raw: str | None):
    if not raw:
        return None
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with _connect() as db:
        row = db.execute("SELECT u.*, k.id AS api_key_id FROM api_keys k JOIN users u ON u.id=k.user_id WHERE k.key_hash=? AND k.revoked_at IS NULL", (digest,)).fetchone()
        if row:
            db.execute("UPDATE api_keys SET last_used_at=? WHERE id=?", (time.time(), row["api_key_id"]))
    return dict(row) if row else None


def list_api_keys(user_id: int):
    with _connect() as db:
        rows = db.execute("SELECT id,name,key_prefix,created_at,last_used_at,revoked_at FROM api_keys WHERE user_id=? ORDER BY created_at DESC", (user_id,)).fetchall()
    return [dict(row) for row in rows]


def revoke_api_key(user_id: int, key_id: int):
    with _connect() as db:
        db.execute("UPDATE api_keys SET revoked_at=? WHERE id=? AND user_id=?", (time.time(), key_id, user_id))


def add_history(user_id: int | None, filename: str, pages: int, mode: str, status: str):
    with _connect() as db:
        cursor = db.execute("INSERT INTO conversion_history(user_id,filename,pages,mode,status,created_at) VALUES(?,?,?,?,?,?)", (user_id, filename[:255], max(0, int(pages)), mode[:32], status[:32], time.time()))
        return cursor.lastrowid


def list_history(user_id: int | None, limit: int = 50):
    if user_id is None:
        return []
    limit = max(1, min(limit, 100))
    with _connect() as db:
        rows = db.execute("SELECT id,filename,pages,mode,status,created_at FROM conversion_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
    return [dict(row) for row in rows]


def create_document(user_id: int, title: str, source_filename: str | None = None, source_type: str = "docx", content_html: str = "", status: str = "draft"):
    now = time.time()
    with _connect() as db:
        cursor = db.execute("INSERT INTO documents(user_id,title,source_filename,source_type,status,editor_html,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)", (user_id, title[:255] or "Untitled document", (source_filename or "")[:255], source_type[:32], status[:32] or "draft", content_html, now, now))
        document_id = cursor.lastrowid
    return get_document(user_id, document_id)


def list_documents(user_id: int, limit: int = 50):
    limit = max(1, min(limit, 100))
    with _connect() as db:
        rows = db.execute("SELECT id,title,source_filename,source_type,status,created_at,updated_at FROM documents WHERE user_id=? ORDER BY updated_at DESC LIMIT ?", (user_id, limit)).fetchall()
    return [dict(row) for row in rows]


def get_document(user_id: int, document_id):
    try:
        document_id = int(document_id)
    except (TypeError, ValueError):
        return None
    with _connect() as db:
        row = db.execute("SELECT id,title,source_filename,source_type,status,editor_html,created_at,updated_at FROM documents WHERE id=? AND user_id=?", (document_id, user_id)).fetchone()
    if not row:
        return None
    document = dict(row)
    document["content_html"] = document.pop("editor_html")
    return document


def update_document(user_id: int, document_id, title: str | None = None, content_html: str | None = None, status: str | None = None):
    current = get_document(user_id, document_id)
    if not current:
        return None
    new_title = current["title"] if title is None else title[:255] or "Untitled document"
    new_html = current["content_html"] if content_html is None else content_html
    new_status = current["status"] if status is None else status[:32] or current["status"]
    with _connect() as db:
        db.execute("UPDATE documents SET title=?,editor_html=?,status=?,updated_at=? WHERE id=? AND user_id=?", (new_title, new_html, new_status, time.time(), int(document_id), user_id))
    return get_document(user_id, document_id)


def delete_document(user_id: int, document_id):
    try:
        document_id = int(document_id)
    except (TypeError, ValueError):
        return False
    with _connect() as db:
        cursor = db.execute("DELETE FROM documents WHERE id=? AND user_id=?", (document_id, user_id))
    return cursor.rowcount > 0


def platform_status():
    return {"database": "sqlite", "database_path": str(DB_PATH), "persistent_storage_configured": bool(os.getenv("PLATFORM_DB_PATH")), "authentication": True, "authentication_protocol": "JWT HS256", "workspace_history": True, "workspace_documents": True, "api_keys": True, "rate_limit_per_minute": RATE_LIMIT_PER_MINUTE}
