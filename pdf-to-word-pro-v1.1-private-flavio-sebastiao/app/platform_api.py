from fastapi import APIRouter, Cookie, Header, HTTPException, Response
from pydantic import BaseModel, Field
import os

from app.platform import (
    authenticate,
    authenticate_api_key,
    create_api_key,
    create_session,
    create_user,
    get_user_from_session,
    list_api_keys,
    list_history,
    revoke_api_key,
    revoke_session,
)

router = APIRouter(prefix="/api")
SESSION_COOKIE = "ptw_session"

class RegisterPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class LoginPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class ApiKeyPayload(BaseModel):
    name: str = Field(default="API key", min_length=1, max_length=80)

def user_from_request(session, api_key):
    return get_user_from_session(session) or authenticate_api_key(api_key)

def require_user(session, api_key=None):
    user = user_from_request(session, api_key)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user

@router.post("/auth/register")
def register(payload: RegisterPayload, response: Response):
    try:
        user_id, email = create_user(payload.email, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    token = create_session(user_id)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=os.getenv("COOKIE_SECURE", "1") == "1", max_age=86400)
    return {"user": {"id": user_id, "email": email, "role": "user"}}

@router.post("/auth/login")
def login(payload: LoginPayload, response: Response):
    user = authenticate(payload.email, payload.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_session(user["id"])
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", secure=os.getenv("COOKIE_SECURE", "1") == "1", max_age=86400)
    return {"user": {"id": user["id"], "email": user["email"], "role": user["role"]}}

@router.post("/auth/logout")
def logout(response: Response, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    revoke_session(session)
    response.delete_cookie(SESSION_COOKIE)
    return {"status": "ok"}

@router.get("/auth/me")
def me(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = user_from_request(session, x_api_key)
    if not user:
        return {"authenticated": False}
    return {"authenticated": True, "user": {"id": user["id"], "email": user["email"], "role": user["role"]}}

@router.get("/workspace/history")
def history(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    return {"items": list_history(user["id"])}

@router.get("/workspace/recent")
def recent(session: str | None = Cookie(default=None, alias=SESSION_COOKIE), x_api_key: str | None = Header(default=None)):
    user = require_user(session, x_api_key)
    return {"items": list_history(user["id"], 10)}

@router.post("/keys")
def issue_key(payload: ApiKeyPayload, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    user = require_user(session)
    key_id, raw = create_api_key(user["id"], payload.name)
    return {"id": key_id, "name": payload.name, "key": raw, "warning": "Store this key securely. It will not be shown again."}

@router.get("/keys")
def keys(session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    user = require_user(session)
    return {"items": list_api_keys(user["id"])}

@router.delete("/keys/{key_id}")
def revoke_key(key_id: int, session: str | None = Cookie(default=None, alias=SESSION_COOKIE)):
    user = require_user(session)
    revoke_api_key(user["id"], key_id)
    return {"status": "revoked", "id": key_id}
