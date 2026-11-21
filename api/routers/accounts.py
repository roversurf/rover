"""
Rover accounts and developer API keys.

Cookie-authenticated routes that change state require the `X-Rover-Client`
header. Browsers can't add a custom header to a cross-site request without
a CORS preflight (which only our own origins pass), so this blocks CSRF.
"""
from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from lib import auth

router = APIRouter()
SECURE_COOKIE = os.getenv("COOKIE_INSECURE", "").lower() not in ("1", "true", "yes")


def _ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else "") or (request.client.host if request.client else "unknown")


def require_client_header(request: Request):
    if request.headers.get("x-rover-client") != "web":
        raise HTTPException(status_code=403, detail="missing_client_header")


async def current_user(request: Request) -> dict:
    user = await auth.session_user(request.cookies.get(auth.SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="not_signed_in")
    return user


async def optional_user(request: Request) -> Optional[dict]:
    try:
        return await auth.session_user(request.cookies.get(auth.SESSION_COOKIE))
    except Exception:
        return None


def _set_session(response: Response, token: str):
    response.set_cookie(
        auth.SESSION_COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True,
        secure=SECURE_COOKIE, samesite="lax", path="/")


def _public(user: dict) -> dict:
    return {"id": user["id"], "email": user["email"], "name": user.get("name") or ""}


class RegisterBody(BaseModel):
    email: str = Field(..., max_length=320)
    name: str = Field("", max_length=80)
    password: str = Field(..., max_length=200)


class LoginBody(BaseModel):
    email: str = Field(..., max_length=320)
    password: str = Field(..., max_length=200)


class DeleteBody(BaseModel):
    password: str = Field(..., max_length=200)


class KeyBody(BaseModel):
    name: str = Field("Default", max_length=60)


@router.post("/auth/register", dependencies=[Depends(require_client_header)])
async def register(body: RegisterBody, request: Request, response: Response):
    if auth.throttled(f"reg:{_ip(request)}", limit=5, window=3600):
        raise HTTPException(status_code=429, detail="too_many_attempts")
    email = auth.validate_email(body.email)
    if not email:
        raise HTTPException(status_code=400, detail="invalid_email")
    problem = auth.password_problem(body.password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    user_id = await auth.create_user(email, body.name.strip(), body.password)
    if not user_id:
        # Don't confirm whether the address is registered.
        raise HTTPException(status_code=400, detail="registration_failed")
    token = await auth.create_session(user_id, _ip(request), request.headers.get("user-agent", ""))
    _set_session(response, token)
    return {"user": {"id": user_id, "email": email, "name": body.name.strip()}}


@router.post("/auth/login", dependencies=[Depends(require_client_header)])
async def login(body: LoginBody, request: Request, response: Response):
    email = (body.email or "").strip().lower()
    if auth.throttled(f"login-ip:{_ip(request)}", limit=20, window=900) or \
            auth.throttled(f"login-email:{email}", limit=8, window=900):
        raise HTTPException(status_code=429, detail="too_many_attempts")
    user = await auth.authenticate(email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="invalid_credentials")
    token = await auth.create_session(user["id"], _ip(request), request.headers.get("user-agent", ""))
    _set_session(response, token)
    return {"user": _public(user)}


@router.post("/auth/logout", dependencies=[Depends(require_client_header)])
async def logout(request: Request, response: Response):
    await auth.delete_session(request.cookies.get(auth.SESSION_COOKIE))
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
async def me(user: dict = Depends(current_user)):
    return {"user": _public(user)}


@router.get("/developer/keys")
async def list_keys(user: dict = Depends(current_user)):
    return {"keys": await auth.list_api_keys(user["id"])}


@router.post("/developer/keys", dependencies=[Depends(require_client_header)])
async def create_key(body: KeyBody, user: dict = Depends(current_user)):
    try:
        key = await auth.create_api_key(user["id"], body.name.strip() or "Default")
    except ValueError:
        raise HTTPException(status_code=400, detail="too_many_keys")
    return {"key": key}  # the only time the full key is ever returned


@router.delete("/developer/keys/{key_id}", dependencies=[Depends(require_client_header)])
async def revoke_key(key_id: int, user: dict = Depends(current_user)):
    if not await auth.revoke_api_key(user["id"], key_id):
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.post("/auth/delete", dependencies=[Depends(require_client_header)])
async def delete_account(body: DeleteBody, request: Request, response: Response, user: dict = Depends(current_user)):
    if auth.throttled(f"delete:{user['id']}", limit=5, window=900):
        raise HTTPException(status_code=429, detail="too_many_attempts")
    if not await auth.delete_user(user["id"], body.password):
        raise HTTPException(status_code=401, detail="invalid_credentials")
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}
