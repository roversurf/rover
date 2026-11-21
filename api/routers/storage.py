"""Rover Storage API (signed-in users only, except public share links)."""
from __future__ import annotations

from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api.routers.accounts import current_user, require_client_header
from lib import storage

router = APIRouter()


class FolderBody(BaseModel):
    name: str = Field(..., max_length=200)
    parent_id: Optional[str] = None


class PatchBody(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    parent_id: Optional[str] = None
    move: bool = False


def _err(e: ValueError):
    code = str(e) or "bad_request"
    status = 507 if code == "server_full" else 413 if code in ("file_too_large", "quota_exceeded") else 400
    raise HTTPException(status_code=status, detail=code)


def _send_file(row: dict) -> FileResponse:
    path = storage.disk_path(row["user_id"], row["id"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="not_found")
    name = row["name"]
    # Always a download: an uploaded HTML or SVG must never render in our origin.
    return FileResponse(path, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, max-age=0",
    })


@router.get("/storage/files")
async def list_files(parent: Optional[str] = Query(None), trash: bool = Query(False), user: dict = Depends(current_user)):
    try:
        items = await storage.list_folder(user["id"], parent, trash)
    except ValueError:
        raise HTTPException(status_code=400, detail="bad_folder")
    return {"items": items, "path": await storage.breadcrumbs(user["id"], parent),
            "usage": await storage.usage(user["id"])}


@router.post("/storage/folders", dependencies=[Depends(require_client_header)])
async def new_folder(body: FolderBody, user: dict = Depends(current_user)):
    try:
        return {"item": await storage.create_folder(user["id"], body.name, body.parent_id)}
    except ValueError as e:
        _err(e)


@router.post("/storage/upload", dependencies=[Depends(require_client_header)])
async def upload(file: UploadFile = File(...), parent_id: Optional[str] = Form(None), user: dict = Depends(current_user)):
    try:
        return {"item": await storage.save_upload(user["id"], file, parent_id or None)}
    except ValueError as e:
        _err(e)


@router.patch("/storage/files/{file_id}", dependencies=[Depends(require_client_header)])
async def patch(file_id: str, body: PatchBody, user: dict = Depends(current_user)):
    try:
        ok = True
        if body.name is not None:
            ok = await storage.rename(user["id"], file_id, body.name)
        if body.move:
            ok = await storage.move(user["id"], file_id, body.parent_id) and ok
    except ValueError as e:
        _err(e)
    if not ok:
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.post("/storage/files/{file_id}/trash", dependencies=[Depends(require_client_header)])
async def to_trash(file_id: str, restore: bool = Query(False), user: dict = Depends(current_user)):
    if not await storage.trash(user["id"], file_id, restore):
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.delete("/storage/files/{file_id}", dependencies=[Depends(require_client_header)])
async def delete(file_id: str, user: dict = Depends(current_user)):
    if not await storage.delete_forever(user["id"], file_id):
        raise HTTPException(status_code=404, detail="not_found")
    return {"ok": True}


@router.post("/storage/files/{file_id}/share", dependencies=[Depends(require_client_header)])
async def share(file_id: str, on: bool = Query(True), user: dict = Depends(current_user)):
    try:
        token = await storage.set_share(user["id"], file_id, on)
    except ValueError:
        raise HTTPException(status_code=404, detail="not_found")
    return {"url": f"/api/storage/s/{token}" if token else None}


@router.get("/storage/files/{file_id}/download")
async def download(file_id: str, user: dict = Depends(current_user)):
    row = await storage.get(user["id"], file_id)
    if not row or row["is_folder"]:
        raise HTTPException(status_code=404, detail="not_found")
    return _send_file(row)


@router.get("/storage/s/{token}")
async def shared(token: str):
    row = await storage.by_share_token(token)
    if not row:
        raise HTTPException(status_code=404, detail="not_found")
    return _send_file(row)
