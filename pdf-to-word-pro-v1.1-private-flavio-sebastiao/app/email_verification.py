import hashlib
import html
import os
import secrets
import smtplib
import time
from email.message import EmailMessage
from urllib.parse import quote

from app.platform import _connect, _is_postgres, _sql

TOKEN_TTL_SECONDS = int(os.getenv("EMAIL_VERIFICATION_TTL_SECONDS", "1800"))
APP_BASE_URL = os.getenv("APP_BASE_URL", "https://pdf-to-word-sbgc.onrender.com").rstrip("/")
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "").strip() or SMTP_USERNAME
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "1") == "1"
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "0") == "1"


def init_email_verification_db():
    if _is_postgres():
        statements = [
            """
            CREATE TABLE IF NOT EXISTS email_verifications (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                email TEXT NOT NULL,
                token_hash TEXT UNIQUE,
                expires_at DOUBLE PRECISION,
                created_at DOUBLE PRECISION NOT NULL,
                verified_at DOUBLE PRECISION
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_email_verifications_token ON email_verifications(token_hash)",
            """
            INSERT INTO email_verifications(user_id,email,created_at,verified_at)
            SELECT id,email,created_at,created_at FROM users
            ON CONFLICT (user_id) DO NOTHING
            """,
        ]
    else:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS email_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE NOT NULL,
                email TEXT NOT NULL,
                token_hash TEXT UNIQUE,
                expires_at REAL,
                created_at REAL NOT NULL,
                verified_at REAL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_email_verifications_token ON email_verifications(token_hash)",
            """
            INSERT OR IGNORE INTO email_verifications(user_id,email,created_at,verified_at)
            SELECT id,email,created_at,created_at FROM users
            """,
        ]
    with _connect() as db:
        for statement in statements:
            db.execute(_sql(statement))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def is_email_verified(user_id: int) -> bool:
    with _connect() as db:
        row = db.execute(_sql("SELECT verified_at FROM email_verifications WHERE user_id=?"), (user_id,)).fetchone()
    return bool(row and row["verified_at"])


def create_verification(user_id: int, email: str) -> str:
    token = secrets.token_urlsafe(48)
    now = time.time()
    token_hash = _token_hash(token)
    expires_at = now + TOKEN_TTL_SECONDS
    with _connect() as db:
        if _is_postgres():
            db.execute(
                _sql("""
                    INSERT INTO email_verifications(user_id,email,token_hash,expires_at,created_at,verified_at)
                    VALUES(?,?,?,?,?,NULL)
                    ON CONFLICT (user_id) DO UPDATE SET
                        email=EXCLUDED.email,
                        token_hash=EXCLUDED.token_hash,
                        expires_at=EXCLUDED.expires_at,
                        created_at=EXCLUDED.created_at,
                        verified_at=NULL
                """),
                (user_id, email, token_hash, expires_at, now),
            )
        else:
            db.execute(
                _sql("""
                    INSERT INTO email_verifications(user_id,email,token_hash,expires_at,created_at,verified_at)
                    VALUES(?,?,?,?,?,NULL)
                    ON CONFLICT(user_id) DO UPDATE SET
                        email=excluded.email,
                        token_hash=excluded.token_hash,
                        expires_at=excluded.expires_at,
                        created_at=excluded.created_at,
                        verified_at=NULL
                """),
                (user_id, email, token_hash, expires_at, now),
            )
    return token


def _send_email(to_email: str, token: str):
    if not SMTP_HOST or not SMTP_FROM:
        raise RuntimeError("Email delivery is not configured. Set SMTP_HOST and SMTP_FROM on the server.")

    verification_url = f"{APP_BASE_URL}/api/auth/verify-email?token={quote(token)}"
    safe_email = html.escape(to_email)
    message = EmailMessage()
    message["Subject"] = "Verify your PDF to Word Professional account"
    message["From"] = SMTP_FROM
    message["To"] = to_email
    message.set_content(
        f"Verify your PDF to Word Professional account by opening this link:\n\n{verification_url}\n\n"
        f"This link expires in 30 minutes. If you did not create this account, you can ignore this email."
    )
    message.add_alternative(
        f"""
        <html><body style='font-family:Arial,sans-serif;line-height:1.6;color:#111827'>
        <div style='max-width:560px;margin:40px auto;padding:32px;border:1px solid #e5e7eb;border-radius:16px'>
        <h1 style='font-size:24px;margin:0 0 12px'>Verify your email</h1>
        <p>Confirm <strong>{safe_email}</strong> to activate your PDF to Word Professional account.</p>
        <p><a href='{verification_url}' style='display:inline-block;padding:12px 18px;border-radius:10px;background:#111827;color:#fff;text-decoration:none'>Verify email</a></p>
        <p style='font-size:13px;color:#6b7280'>This verification link expires in 30 minutes.</p>
        </div></body></html>
        """,
        subtype="html",
    )

    if SMTP_USE_SSL:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as server:
            if SMTP_USERNAME:
                server.login(SMTP_USERNAME, SMTP_PASSWORD)
            server.send_message(message)
        return

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as server:
        server.ehlo()
        if SMTP_USE_TLS:
            server.starttls()
            server.ehlo()
        if SMTP_USERNAME:
            server.login(SMTP_USERNAME, SMTP_PASSWORD)
        server.send_message(message)


def start_email_verification(user_id: int, email: str):
    token = create_verification(user_id, email)
    _send_email(email, token)


def verify_token(token: str) -> bool:
    if not token:
        return False
    now = time.time()
    with _connect() as db:
        row = db.execute(
            _sql("SELECT id,user_id FROM email_verifications WHERE token_hash=? AND verified_at IS NULL AND expires_at>?"),
            (_token_hash(token), now),
        ).fetchone()
        if not row:
            return False
        db.execute(
            _sql("UPDATE email_verifications SET verified_at=?,token_hash=NULL,expires_at=NULL WHERE id=?"),
            (now, row["id"]),
        )
    return True


def resend_verification(email: str) -> bool:
    email = email.strip().lower()
    with _connect() as db:
        user = db.execute(_sql("SELECT id,email FROM users WHERE email=?"), (email,)).fetchone()
    if not user or is_email_verified(user["id"]):
        return False
    start_email_verification(user["id"], user["email"])
    return True
