"""
Rover Storage: per-user files and folders.

File bytes live on disk under STORAGE_DIR/<user_id>/<uuid> (names never come
from the user, so no path tricks are possible); metadata lives in Postgres.
Every query is scoped to the owner's user_id. Downloads are always sent as
attachments with nosniff, so an uploaded HTML/SVG file can't run in our origin.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from pathlib import Path

ROOT = Path(os.getenv("STORAGE_DIR", Path(__file__).resolve().parent.parent / "data" / "storage"))
MAX_FILE = int(os.getenv("STORAGE_MAX_FILE_MB", "512")) * 1024 * 1024
# Uploads stop (for everyone) before the shared disk gets dangerously full.
MIN_FREE = int(os.getenv("STORAGE_MIN_FREE_GB", "20")) * 1024 ** 3
_ready = False


async def _pool():
    from lib.db import Database
    return await Database.get_pool()


async def ensure_tables():
    global _ready
    if _ready:
        return
    from lib.auth import ensure_tables as auth_tables
    from lib.db import run_ddl
    await auth_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        await run_ddl(conn, """
            CREATE TABLE IF NOT EXISTS storage_files (
                id UUID PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                parent_id UUID REFERENCES storage_files(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                is_folder BOOLEAN NOT NULL DEFAULT FALSE,
                size BIGINT NOT NULL DEFAULT 0,
                mime TEXT,
                sha256 TEXT,
                hidden BOOLEAN NOT NULL DEFAULT FALSE,
                share_token TEXT UNIQUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                trashed_at TIMESTAMPTZ
            );
            CREATE INDEX IF NOT EXISTS storage_files_owner ON storage_files (user_id, parent_id);
        """)
    ROOT.mkdir(parents=True, exist_ok=True)
    _ready = True


def disk_path(user_id: int, file_id) -> Path:
    return ROOT / str(int(user_id)) / str(uuid.UUID(str(file_id)))


def clean_name(name: str) -> str:
    name = (name or "").replace("/", "_").replace("\\", "_").replace("\x00", "").strip()
    return (name[:200] or "untitled")


async def usage(user_id: int) -> dict:
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        used = await conn.fetchval("SELECT COALESCE(SUM(size), 0) FROM storage_files WHERE user_id = $1", user_id)
        quota = await conn.fetchval("SELECT storage_quota_bytes FROM users WHERE id = $1", user_id)
    return {"used": int(used or 0), "quota": int(quota or 0)}


async def list_folder(user_id: int, parent_id: str | None, trash: bool = False) -> list[dict]:
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        if trash:
            rows = await conn.fetch(
                "SELECT * FROM storage_files WHERE user_id = $1 AND trashed_at IS NOT NULL AND NOT hidden "
                "ORDER BY trashed_at DESC", user_id)
        else:
            rows = await conn.fetch(
                "SELECT * FROM storage_files WHERE user_id = $1 AND parent_id IS NOT DISTINCT FROM $2 "
                "AND trashed_at IS NULL AND NOT hidden ORDER BY is_folder DESC, lower(name)",
                user_id, uuid.UUID(parent_id) if parent_id else None)
    return [_public(r) for r in rows]


def _public(r) -> dict:
    return {"id": str(r["id"]), "name": r["name"], "is_folder": r["is_folder"], "size": r["size"],
            "mime": r["mime"], "parent_id": str(r["parent_id"]) if r["parent_id"] else None,
            "created_at": r["created_at"].isoformat(), "updated_at": r["updated_at"].isoformat(),
            "shared": bool(r["share_token"]), "trashed": r["trashed_at"] is not None}


async def get(user_id: int, file_id: str) -> dict | None:
    await ensure_tables()
    try:
        fid = uuid.UUID(file_id)
    except ValueError:
        return None
    pool = await _pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM storage_files WHERE id = $1 AND user_id = $2", fid, user_id)
    return dict(row) if row else None


async def breadcrumbs(user_id: int, folder_id: str | None) -> list[dict]:
    out = []
    while folder_id and len(out) < 30:
        f = await get(user_id, folder_id)
        if not f or not f["is_folder"]:
            break
        out.insert(0, {"id": str(f["id"]), "name": f["name"]})
        folder_id = str(f["parent_id"]) if f["parent_id"] else None
    return out


async def _check_parent(conn, user_id: int, parent_id: str | None):
    if not parent_id:
        return None
    pid = uuid.UUID(parent_id)
    ok = await conn.fetchval("SELECT 1 FROM storage_files WHERE id = $1 AND user_id = $2 AND is_folder "
                             "AND trashed_at IS NULL", pid, user_id)
    if not ok:
        raise ValueError("parent_not_found")
    return pid


async def create_folder(user_id: int, name: str, parent_id: str | None) -> dict:
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        pid = await _check_parent(conn, user_id, parent_id)
        row = await conn.fetchrow(
            "INSERT INTO storage_files (id, user_id, parent_id, name, is_folder) VALUES ($1, $2, $3, $4, TRUE) "
            "RETURNING *", uuid.uuid4(), user_id, pid, clean_name(name))
    return _public(row)


async def save_upload(user_id: int, upload, parent_id: str | None, hidden: bool = False) -> dict:
    """Streams an UploadFile to disk, enforcing the per-file limit and the user's quota."""
    await ensure_tables()
    import shutil
    disk_free = shutil.disk_usage(ROOT).free
    if disk_free < MIN_FREE:
        raise ValueError("server_full")
    u = await usage(user_id)
    room = max(0, min(u["quota"] - u["used"], disk_free - MIN_FREE))
    fid = uuid.uuid4()
    path = disk_path(user_id, fid)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    try:
        with open(path, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE:
                    raise ValueError("file_too_large")
                if size > room:
                    raise ValueError("quota_exceeded")
                digest.update(chunk)
                out.write(chunk)
        pool = await _pool()
        async with pool.acquire() as conn:
            pid = await _check_parent(conn, user_id, parent_id)
            row = await conn.fetchrow(
                "INSERT INTO storage_files (id, user_id, parent_id, name, size, mime, sha256, hidden) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING *",
                fid, user_id, pid, clean_name(upload.filename), size,
                (upload.content_type or "application/octet-stream")[:120], digest.hexdigest(), hidden)
        return _public(row)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


async def rename(user_id: int, file_id: str, name: str) -> bool:
    pool = await _pool()
    async with pool.acquire() as conn:
        res = await conn.execute("UPDATE storage_files SET name = $3, updated_at = now() WHERE id = $1 AND user_id = $2",
                                 uuid.UUID(file_id), user_id, clean_name(name))
    return res.endswith(" 1")


async def move(user_id: int, file_id: str, parent_id: str | None) -> bool:
    pool = await _pool()
    async with pool.acquire() as conn:
        pid = await _check_parent(conn, user_id, parent_id)
        if pid and str(pid) == file_id:
            raise ValueError("invalid_move")
        # A folder can't go inside itself or its own subfolders.
        if pid:
            cycle = await conn.fetchval("""
                WITH RECURSIVE up AS (
                    SELECT id, parent_id FROM storage_files WHERE id = $1
                    UNION ALL SELECT f.id, f.parent_id FROM storage_files f JOIN up ON f.id = up.parent_id)
                SELECT 1 FROM up WHERE id = $2 LIMIT 1""", pid, uuid.UUID(file_id))
            if cycle:
                raise ValueError("invalid_move")
        res = await conn.execute("UPDATE storage_files SET parent_id = $3, updated_at = now() WHERE id = $1 AND user_id = $2",
                                 uuid.UUID(file_id), user_id, pid)
    return res.endswith(" 1")


async def trash(user_id: int, file_id: str, restore: bool = False) -> bool:
    pool = await _pool()
    async with pool.acquire() as conn:
        res = await conn.execute(
            f"UPDATE storage_files SET trashed_at = {'NULL' if restore else 'now()'} WHERE id = $1 AND user_id = $2",
            uuid.UUID(file_id), user_id)
    return res.endswith(" 1")


async def delete_forever(user_id: int, file_id: str) -> bool:
    """Removes the row (children cascade) and every file's bytes on disk."""
    pool = await _pool()
    async with pool.acquire() as conn:
        ids = await conn.fetch("""
            WITH RECURSIVE tree AS (
                SELECT id, is_folder FROM storage_files WHERE id = $1 AND user_id = $2
                UNION ALL SELECT f.id, f.is_folder FROM storage_files f JOIN tree t ON f.parent_id = t.id)
            SELECT id, is_folder FROM tree""", uuid.UUID(file_id), user_id)
        if not ids:
            return False
        await conn.execute("DELETE FROM storage_files WHERE id = $1 AND user_id = $2", uuid.UUID(file_id), user_id)
    for r in ids:
        if not r["is_folder"]:
            disk_path(user_id, r["id"]).unlink(missing_ok=True)
    return True


async def set_share(user_id: int, file_id: str, on: bool) -> str | None:
    token = secrets.token_urlsafe(18) if on else None
    pool = await _pool()
    async with pool.acquire() as conn:
        res = await conn.execute(
            "UPDATE storage_files SET share_token = $3 WHERE id = $1 AND user_id = $2 AND NOT is_folder",
            uuid.UUID(file_id), user_id, token)
    if not res.endswith(" 1"):
        raise ValueError("not_found")
    return token


async def by_share_token(token: str) -> dict | None:
    if not token or len(token) > 64:
        return None
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM storage_files WHERE share_token = $1 AND trashed_at IS NULL", token)
    return dict(row) if row else None
