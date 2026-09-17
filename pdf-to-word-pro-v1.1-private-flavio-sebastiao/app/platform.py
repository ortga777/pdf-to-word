import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(os.getenv("PLATFORM_DB_PATH", "/tmp/pdf_to_word_platform.sqlite3"))
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "86400"))
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))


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
            CREATE INDEX IF NOT EXISTS idx_history_user_created ON conversion_history(user_id, created_at DESC);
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
            cursor = db.execute(
                "INSERT INTO users(email, password_hash, created_at) VALUES(?,?,?)",
                (email, _password_hash(password), time.time()),
            )
            return cursor.lastrowid, email
    except sqlite3.IntegrityError as exc:
        raise ValueError("An account with this email already exists.") from exc


def authenticate(email: str, password: str):
    with _connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
    if not user or not verify_password(password, user["password_hash"]):
        return None
    return dict(user)


def create_session(user_id: int) -> str:
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    now = time.time()
    with _connect() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        db.execute(
            "INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
            (digest, user_id, now + SESSION_TTL, now),
        )
    return raw


def get_user_from_session(token: str | None):
    if not token:
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    with _connect() as db:
        row = db.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>?",
            (digest, time.time()),
        ).fetchone()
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
        cursor = db.execute(
            "INSERT INTO api_keys(user_id,name,key_hash,key_prefix,created_at) VALUES(?,?,?,?,?)",
            (user_id, name.strip()[:80] or "Default key", digest, raw[:12], time.time()),
        )
        return cursor.lastrowid, raw


def authenticate_api_key(raw: str | None):
    if not raw:
        return None
    digest = hashlib.sha256(raw.encode()).hexdigest()
    with _connect() as db:
        row = db.execute(
            "SELECT u.*, k.id AS api_key_id FROM api_keys k JOIN users u ON u.id=k.user_id WHERE k.key_hash=? AND k.revoked_at IS NULL",
            (digest,),
        ).fetchone()
        if row:
            db.execute("UPDATE api_keys SET last_used_at=? WHERE id=?", (time.time(), row["api_key_id"]))
    return dict(row) if row else None


def list_api_keys(user_id: int):
    with _connect() as db:
        rows = db.execute(
            "SELECT id,name,key_prefix,created_at,last_used_at,revoked_at FROM api_keys WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def revoke_api_key(user_id: int, key_id: int):
    with _connect() as db:
        db.execute("UPDATE api_keys SET revoked_at=? WHERE id=? AND user_id=?", (time.time(), key_id, user_id))


def add_history(user_id: int | None, filename: str, pages: int, mode: str, status: str):
    with _connect() as db:
        cursor = db.execute(
            "INSERT INTO conversion_history(user_id,filename,pages,mode,status,created_at) VALUES(?,?,?,?,?,?)",
            (user_id, filename[:255], max(0, int(pages)), mode[:32], status[:32], time.time()),
        )
        return cursor.lastrowid


def list_history(user_id: int | None, limit: int = 50):
    if user_id is None:
        return []
    limit = max(1, min(limit, 100))
    with _connect() as db:
        rows = db.execute(
            "SELECT id,filename,pages,mode,status,created_at FROM conversion_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def platform_status():
    return {
        "database": "sqlite",
        "database_path": str(DB_PATH),
        "persistent_storage_configured": bool(os.getenv("PLATFORM_DB_PATH")),
        "authentication": True,
        "workspace_history": True,
        "api_keys": True,
        "rate_limit_per_minute": RATE_LIMIT_PER_MINUTE,
    }
