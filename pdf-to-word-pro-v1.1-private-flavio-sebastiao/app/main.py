"""Production entrypoint for PDF to Word Professional Platform V2.5.2."""
import hashlib
import json
import os
import time

from fastapi.responses import JSONResponse, RedirectResponse

os.environ.setdefault("APP_VERSION", "2.5.2")

from app.main_v24 import app
from app.email_verification import (
    init_email_verification_db,
    is_email_verified,
    resend_verification,
    start_email_verification,
    verify_token,
)
from app.platform import authenticate, create_session, create_user, SESSION_TTL

init_email_verification_db()

SESSION_COOKIE = "ptw_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1") == "1"
RESEND_WINDOW_SECONDS = int(os.getenv("EMAIL_RESEND_WINDOW_SECONDS", "600"))
_RESEND_RATE = {}


def _cookie_kwargs():
    return {
        "key": SESSION_COOKIE,
        "httponly": True,
        "samesite": "lax",
        "secure": COOKIE_SECURE,
        "max_age": SESSION_TTL,
    }


def _resend_allowed(request, email):
    identity = f"{request.client.host if request.client else 'unknown'}:{email}".encode("utf-8")
    key = hashlib.sha256(identity).hexdigest()
    now = time.time()
    last = _RESEND_RATE.get(key, 0)
    if now - last < RESEND_WINDOW_SECONDS:
        return False
    _RESEND_RATE[key] = now
    return True


@app.middleware("http")
async def email_verification_middleware(request, call_next):
    path = request.url.path

    if path == "/api/auth/register" and request.method == "POST":
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            email = str(payload.get("email", "")).strip().lower()
            password = str(payload.get("password", ""))
            user_id, normalized_email = create_user(email, password)
            try:
                start_email_verification(user_id, normalized_email)
            except Exception:
                return JSONResponse(
                    status_code=503,
                    content={"detail": "Account created, but the verification email could not be sent. Configure the email service and use resend verification."},
                )
            return JSONResponse(
                status_code=201,
                content={
                    "verification_required": True,
                    "message": "Account created. Check your email to verify your account before signing in.",
                    "user": {"id": user_id, "email": normalized_email, "role": "user"},
                },
            )
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc)})
        except (json.JSONDecodeError, AttributeError, TypeError):
            return JSONResponse(status_code=400, content={"detail": "Invalid request payload."})

    if path == "/api/auth/login" and request.method == "POST":
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            email = str(payload.get("email", "")).strip().lower()
            password = str(payload.get("password", ""))
            user = authenticate(email, password)
            if not user:
                return JSONResponse(status_code=401, content={"detail": "Invalid email or password."})
            if not is_email_verified(user["id"]):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Email not verified. Check your inbox or request a new verification email.", "email_verification_required": True, "email": user["email"]},
                )
            response = JSONResponse(content={"user": {"id": user["id"], "email": user["email"], "role": user["role"]}})
            response.set_cookie(value=create_session(user["id"]), **_cookie_kwargs())
            return response
        except (json.JSONDecodeError, AttributeError, TypeError):
            return JSONResponse(status_code=400, content={"detail": "Invalid request payload."})

    if path == "/api/auth/verify-email" and request.method == "GET":
        token = request.query_params.get("token", "")
        if verify_token(token):
            return RedirectResponse(url="/?email_verified=1", status_code=303)
        return RedirectResponse(url="/?email_verified=0", status_code=303)

    if path == "/api/auth/resend-verification" and request.method == "POST":
        try:
            payload = json.loads((await request.body()).decode("utf-8"))
            email = str(payload.get("email", "")).strip().lower()
            if not email or "@" not in email:
                return JSONResponse(status_code=400, content={"detail": "A valid email address is required."})
            if not _resend_allowed(request, email):
                return JSONResponse(status_code=429, content={"detail": "Please wait before requesting another verification email."})
            try:
                resend_verification(email)
            except RuntimeError as exc:
                return JSONResponse(status_code=503, content={"detail": str(exc)})
            return JSONResponse(status_code=200, content={"message": "If the account is eligible, a new verification email has been sent."})
        except (json.JSONDecodeError, AttributeError, TypeError):
            return JSONResponse(status_code=400, content={"detail": "Invalid request payload."})

    return await call_next(request)


__all__ = ["app"]
