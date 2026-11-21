"""Rover Mail API."""
from __future__ import annotations

import hmac
import os
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field

from api.routers.accounts import current_user, require_client_header
from api.routers.storage import _send_file
from lib import auth, mail, storage

router = APIRouter()


class ClaimBody(BaseModel):
    local: str = Field(..., max_length=40)
    display_name: str = Field("", max_length=80)


class SendBody(BaseModel):
    to: str = Field(..., max_length=4000)
    cc: str = Field("", max_length=4000)
    subject: str = Field("", max_length=300)
    body: str = Field("", max_length=200_000)
    attachments: List[str] = []
    in_reply_to: Optional[int] = None


class UpdateBody(BaseModel):
    folder: Optional[str] = None
    starred: Optional[bool] = None
    is_read: Optional[bool] = None


class InboundBody(BaseModel):
    sender: str = Field(..., max_length=320, alias="from")
    sender_name: str = Field("", max_length=120)
    to: List[str]
    subject: str = Field("", max_length=1000)
    text: str = Field("", max_length=400_000)


def _err(e: ValueError):
    raise HTTPException(status_code=400, detail=str(e) or "bad_request")


@router.get("/mail/me")
async def me(user: dict = Depends(current_user)):
    acc = await mail.account(user["id"])
    return {"account": acc, "domain": mail.DOMAIN, "external_sending": mail.smtp_configured(),
            "unread": await mail.counts(user["id"]) if acc else {}}


@router.post("/mail/claim", dependencies=[Depends(require_client_header)])
async def claim(body: ClaimBody, user: dict = Depends(current_user)):
    try:
        return {"account": await mail.claim(user["id"], body.local, body.display_name or user.get("name") or "")}
    except ValueError as e:
        _err(e)


@router.get("/mail/messages")
async def messages(folder: str = Query("inbox"), q: Optional[str] = Query(None, max_length=100),
                   before: Optional[int] = Query(None), user: dict = Depends(current_user)):
    try:
        return {"messages": await mail.list_messages(user["id"], folder, q, before=before),
                "unread": await mail.counts(user["id"])}
    except ValueError as e:
        _err(e)


@router.get("/mail/messages/{msg_id}")
async def message(msg_id: int, user: dict = Depends(current_user)):
    m = await mail.get_message(user["id"], msg_id)
    if not m:
        raise HTTPException(status_code=404, detail="not_found")
    return {"message": m}


@router.patch("/mail/messages/{msg_id}", dependencies=[Depends(require_client_header)])
async def update(msg_id: int, body: UpdateBody, user: dict = Depends(current_user)):
    try:
        ok = await mail.update(user["id"], msg_id, folder=body.folder, starred=body.starred, is_read=body.is_read)
    except ValueError as e:
        _err(e)
    if not ok:
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.delete("/mail/messages/{msg_id}", dependencies=[Depends(require_client_header)])
async def delete(msg_id: int, user: dict = Depends(current_user)):
    if not await mail.delete(user["id"], msg_id):
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.post("/mail/send", dependencies=[Depends(require_client_header)])
async def send(body: SendBody, user: dict = Depends(current_user)):
    if auth.throttled(f"mail-send:{user['id']}", limit=30, window=600):
        raise HTTPException(status_code=429, detail="too_many_attempts")
    try:
        return await mail.send(user["id"], body.to, body.cc, body.subject, body.body, body.attachments, body.in_reply_to)
    except ValueError as e:
        _err(e)
    except Exception as e:  # SMTP problems
        raise HTTPException(status_code=502, detail=f"smtp_error: {type(e).__name__}")


@router.post("/mail/attachments", dependencies=[Depends(require_client_header)])
async def upload_attachment(file: UploadFile = File(...), user: dict = Depends(current_user)):
    """Attachments are stored as hidden Storage files of the sender (they count toward the quota)."""
    try:
        return {"item": await storage.save_upload(user["id"], file, None, hidden=True)}
    except ValueError as e:
        raise HTTPException(status_code=413, detail=str(e))


@router.get("/mail/messages/{msg_id}/attachments/{file_id}")
async def attachment(msg_id: int, file_id: str, user: dict = Depends(current_user)):
    row = await mail.attachment_for(user["id"], msg_id, file_id)
    if not row:
        raise HTTPException(status_code=404, detail="not_found")
    return _send_file(row)


@router.post("/mail/inbound")
async def inbound(body: InboundBody, request: Request):
    """Webhook for mail from other domains (e.g. a Cloudflare Email Worker)."""
    secret = os.getenv("MAIL_INBOUND_SECRET", "")
    given = request.headers.get("x-mail-secret", "")
    if not secret or not hmac.compare_digest(secret, given):
        raise HTTPException(status_code=403, detail="forbidden")
    n = await mail.inbound(body.sender, body.sender_name, body.to, body.subject, body.text)
    return {"delivered": n}
