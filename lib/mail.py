"""
Rover Mail.

- Every Rover account can claim one address on MAIL_DOMAIN (default roversurf.com).
- Mail between Rover addresses is delivered instantly (a copy in the sender's
  Sent folder and one in each recipient's Inbox).
- Outgoing mail to other domains goes through SMTP when SMTP_HOST etc. are set
  (any provider: Brevo, Mailgun, Gmail, your own server).
- Incoming mail from other domains arrives through POST /api/mail/inbound,
  protected by MAIL_INBOUND_SECRET. Cloudflare Email Routing (free) can forward
  a domain's mail to a small Worker that calls it.
- Bodies are plain text only. Nothing a sender writes is ever rendered as HTML,
  so mail can't run scripts in the Rover site.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

DOMAIN = os.getenv("MAIL_DOMAIN", "roversurf.com").lower()
LOCAL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{1,30}[a-z0-9])?$")
ADDR_RE = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,255}\.[a-z]{2,63}$", re.I)
RESERVED = {"admin", "root", "postmaster", "abuse", "noreply", "no-reply", "support", "security", "mail",
            "hostmaster", "webmaster", "info", "rover", "turcolabs", "help"}
FOLDERS = ("inbox", "sent", "drafts", "trash", "spam", "archive")
DAILY_SEND_LIMIT = int(os.getenv("MAIL_DAILY_LIMIT", "200"))
# Outside mail goes through a provider with a small shared quota (Brevo free:
# 300/day for everyone), and spam from one account would hurt the whole domain.
EXTERNAL_DAILY_LIMIT = int(os.getenv("MAIL_EXTERNAL_DAILY_LIMIT", "20"))
EXTERNAL_MIN_ACCOUNT_DAYS = int(os.getenv("MAIL_EXTERNAL_MIN_ACCOUNT_DAYS", "3"))
_ready = False


async def _pool():
    from lib.db import Database
    return await Database.get_pool()


async def ensure_tables():
    global _ready
    if _ready:
        return
    from lib.storage import ensure_tables as storage_tables
    from lib.db import run_ddl
    await storage_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        await run_ddl(conn, """
            CREATE TABLE IF NOT EXISTS mail_accounts (
                user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                address TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS mail_messages (
                id BIGSERIAL PRIMARY KEY,
                owner_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                folder TEXT NOT NULL,
                from_addr TEXT NOT NULL,
                from_name TEXT NOT NULL DEFAULT '',
                to_addrs TEXT[] NOT NULL DEFAULT '{}',
                cc_addrs TEXT[] NOT NULL DEFAULT '{}',
                subject TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                attachments JSONB NOT NULL DEFAULT '[]',
                is_read BOOLEAN NOT NULL DEFAULT FALSE,
                starred BOOLEAN NOT NULL DEFAULT FALSE,
                message_id TEXT,
                in_reply_to BIGINT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            );
            CREATE INDEX IF NOT EXISTS mail_messages_box ON mail_messages (owner_id, folder, created_at DESC);
        """)
    _ready = True


async def account(user_id: int) -> dict | None:
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT address, display_name FROM mail_accounts WHERE user_id = $1", user_id)
    return dict(row) if row else None


async def claim(user_id: int, local: str, display_name: str) -> dict:
    local = (local or "").strip().lower()
    if not LOCAL_RE.match(local) or local in RESERVED or ".." in local:
        raise ValueError("invalid_address")
    await ensure_tables()
    address = f"{local}@{DOMAIN}"
    pool = await _pool()
    async with pool.acquire() as conn:
        if await conn.fetchval("SELECT 1 FROM mail_accounts WHERE user_id = $1", user_id):
            raise ValueError("already_has_address")
        ok = await conn.fetchval(
            "INSERT INTO mail_accounts (user_id, address, display_name) VALUES ($1, $2, $3) "
            "ON CONFLICT (address) DO NOTHING RETURNING true", user_id, address, (display_name or "")[:80])
    if not ok:
        raise ValueError("address_taken")
    return {"address": address, "display_name": display_name or ""}


def _row(r, full: bool = False) -> dict:
    out = {"id": r["id"], "folder": r["folder"], "from": r["from_addr"], "from_name": r["from_name"],
           "to": list(r["to_addrs"]), "cc": list(r["cc_addrs"]), "subject": r["subject"],
           "snippet": re.sub(r"\s+", " ", r["body"])[:160], "is_read": r["is_read"], "starred": r["starred"],
           "created_at": r["created_at"].isoformat(),
           "attachments": json.loads(r["attachments"]) if isinstance(r["attachments"], str) else r["attachments"]}
    if full:
        out["body"] = r["body"]
        out["in_reply_to"] = r["in_reply_to"]
    return out


async def list_messages(user_id: int, folder: str, q: str | None, limit: int = 50, before: int | None = None) -> list[dict]:
    if folder not in FOLDERS and folder != "starred":
        raise ValueError("bad_folder")
    await ensure_tables()
    pool = await _pool()
    where = ["owner_id = $1"]
    args: list = [user_id]
    if folder == "starred":
        where.append("starred AND folder <> 'trash'")
    else:
        args.append(folder)
        where.append(f"folder = ${len(args)}")
    if q:
        args.append(f"%{q[:100]}%")
        n = len(args)
        where.append(f"(subject ILIKE ${n} OR body ILIKE ${n} OR from_addr ILIKE ${n} OR from_name ILIKE ${n})")
    if before:
        args.append(before)
        where.append(f"id < ${len(args)}")
    args.append(min(limit, 100))
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT * FROM mail_messages WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ${len(args)}", *args)
    return [_row(r) for r in rows]


async def counts(user_id: int) -> dict:
    pool = await _pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT folder, count(*) FILTER (WHERE NOT is_read) AS unread FROM mail_messages "
            "WHERE owner_id = $1 GROUP BY folder", user_id)
    return {r["folder"]: r["unread"] for r in rows}


async def get_message(user_id: int, msg_id: int, mark_read: bool = True) -> dict | None:
    await ensure_tables()
    pool = await _pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM mail_messages WHERE id = $1 AND owner_id = $2", msg_id, user_id)
        if row and mark_read and not row["is_read"]:
            await conn.execute("UPDATE mail_messages SET is_read = TRUE WHERE id = $1", msg_id)
    return _row(row, full=True) if row else None


async def update(user_id: int, msg_id: int, *, folder: str | None = None, starred: bool | None = None,
                 is_read: bool | None = None) -> bool:
    sets, args = [], [msg_id, user_id]
    if folder is not None:
        if folder not in FOLDERS:
            raise ValueError("bad_folder")
        args.append(folder)
        sets.append(f"folder = ${len(args)}")
    if starred is not None:
        args.append(starred)
        sets.append(f"starred = ${len(args)}")
    if is_read is not None:
        args.append(is_read)
        sets.append(f"is_read = ${len(args)}")
    if not sets:
        return True
    pool = await _pool()
    async with pool.acquire() as conn:
        res = await conn.execute(f"UPDATE mail_messages SET {', '.join(sets)} WHERE id = $1 AND owner_id = $2", *args)
    return res.endswith(" 1")


async def delete(user_id: int, msg_id: int) -> bool:
    """Trash first; deleting from Trash removes it for good."""
    pool = await _pool()
    async with pool.acquire() as conn:
        folder = await conn.fetchval("SELECT folder FROM mail_messages WHERE id = $1 AND owner_id = $2", msg_id, user_id)
        if folder is None:
            return False
        if folder == "trash":
            await conn.execute("DELETE FROM mail_messages WHERE id = $1 AND owner_id = $2", msg_id, user_id)
        else:
            await conn.execute("UPDATE mail_messages SET folder = 'trash' WHERE id = $1", msg_id)
    return True


def _split(addrs) -> list[str]:
    if isinstance(addrs, str):
        addrs = re.split(r"[,;\s]+", addrs)
    out = []
    for a in addrs or []:
        a = (a or "").strip().strip("<>").lower()
        if a and a not in out:
            out.append(a)
    return out


def smtp_configured() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))


def _smtp_send(sender: str, sender_name: str, to: list[str], cc: list[str], subject: str, body: str, msgid: str):
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender)) if sender_name else sender
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject
    msg["Message-ID"] = msgid
    msg.set_content(body)
    host, port = os.getenv("SMTP_HOST"), int(os.getenv("SMTP_PORT", "587"))
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
            s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as s:
            s.starttls(context=ctx)
            s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
            s.send_message(msg)


async def send(user_id: int, to, cc, subject: str, body: str, attachments: list[str], in_reply_to: int | None) -> dict:
    from lib import storage
    me = await account(user_id)
    if not me:
        raise ValueError("no_address")
    to, cc = _split(to), _split(cc)
    everyone = to + [c for c in cc if c not in to]
    if not everyone:
        raise ValueError("no_recipients")
    if len(everyone) > 50:
        raise ValueError("too_many_recipients")
    bad = [a for a in everyone if not ADDR_RE.match(a)]
    if bad:
        raise ValueError("invalid_recipient:" + ",".join(bad[:3]))
    subject, body = (subject or "")[:300], (body or "")[:200_000]

    pool = await _pool()
    async with pool.acquire() as conn:
        sent_today = await conn.fetchval(
            "SELECT count(*) FROM mail_messages WHERE owner_id = $1 AND folder = 'sent' "
            "AND created_at > now() - interval '1 day'", user_id)
    if sent_today >= DAILY_SEND_LIMIT:
        raise ValueError("daily_limit")

    files = []
    for fid in attachments[:10]:
        f = await storage.get(user_id, fid)
        if not f or f["is_folder"]:
            raise ValueError("attachment_not_found")
        files.append({"id": str(f["id"]), "owner": user_id, "name": f["name"], "size": f["size"], "mime": f["mime"]})
    if sum(f["size"] for f in files) > 25 * 1024 * 1024:
        raise ValueError("attachments_too_large")

    local = [a for a in everyone if a.endswith("@" + DOMAIN)]
    external = [a for a in everyone if a not in local]
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT user_id, address FROM mail_accounts WHERE address = ANY($1::text[])", local)
    known = {r["address"]: r["user_id"] for r in rows}
    missing = [a for a in local if a not in known]
    if missing:
        raise ValueError("unknown_recipient:" + ",".join(missing[:3]))
    if external and not smtp_configured():
        raise ValueError("external_not_configured")
    if external:
        async with pool.acquire() as conn:
            age_ok = await conn.fetchval(
                "SELECT created_at < now() - make_interval(days => $2) FROM users WHERE id = $1",
                user_id, EXTERNAL_MIN_ACCOUNT_DAYS)
            ext_today = await conn.fetchval(
                "SELECT count(*) FROM mail_messages m WHERE owner_id = $1 AND folder = 'sent' "
                "AND created_at > now() - interval '1 day' AND EXISTS ("
                "SELECT 1 FROM unnest(m.to_addrs || m.cc_addrs) a WHERE a NOT LIKE '%@' || $2)", user_id, DOMAIN)
        if not age_ok:
            raise ValueError("external_new_account")
        if ext_today >= EXTERNAL_DAILY_LIMIT:
            raise ValueError("external_daily_limit")
    if external and files:
        raise ValueError("external_attachments_unsupported")

    msgid = make_msgid(domain=DOMAIN)
    if external:
        await asyncio.to_thread(_smtp_send, me["address"], me["display_name"], [a for a in to if a in external],
                                [a for a in cc if a in external], subject, body, msgid)
    att = json.dumps(files)
    async with pool.acquire() as conn:
        async with conn.transaction():
            sent_id = await conn.fetchval(
                "INSERT INTO mail_messages (owner_id, folder, from_addr, from_name, to_addrs, cc_addrs, subject, body, "
                "attachments, is_read, message_id, in_reply_to) VALUES ($1, 'sent', $2, $3, $4, $5, $6, $7, $8, TRUE, $9, $10) "
                "RETURNING id", user_id, me["address"], me["display_name"], to, cc, subject, body, att, msgid, in_reply_to)
            for addr in dict.fromkeys(local):
                await conn.execute(
                    "INSERT INTO mail_messages (owner_id, folder, from_addr, from_name, to_addrs, cc_addrs, subject, body, "
                    "attachments, message_id) VALUES ($1, 'inbox', $2, $3, $4, $5, $6, $7, $8, $9)",
                    known[addr], me["address"], me["display_name"], to, cc, subject, body, att, msgid)
    return {"id": sent_id, "delivered": len(local), "external": len(external)}


async def inbound(sender: str, sender_name: str, recipients: list[str], subject: str, body: str) -> int:
    """External mail for our domain (from the inbound webhook)."""
    await ensure_tables()
    rcpts = [a for a in _split(recipients) if a.endswith("@" + DOMAIN)]
    if not rcpts:
        return 0
    pool = await _pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT user_id FROM mail_accounts WHERE address = ANY($1::text[])", rcpts)
        for r in rows:
            await conn.execute(
                "INSERT INTO mail_messages (owner_id, folder, from_addr, from_name, to_addrs, subject, body) "
                "VALUES ($1, 'inbox', $2, $3, $4, $5, $6)",
                r["user_id"], (sender or "")[:320].lower(), (sender_name or "")[:120], rcpts,
                (subject or "")[:300], (body or "")[:200_000])
    return len(rows)


async def attachment_for(user_id: int, msg_id: int, file_id: str) -> dict | None:
    """The stored file behind an attachment, if this user owns a copy of the message that lists it."""
    msg = await get_message(user_id, msg_id, mark_read=False)
    if not msg:
        return None
    meta = next((a for a in msg["attachments"] if a.get("id") == file_id), None)
    if not meta:
        return None
    from lib import storage
    return await storage.get(int(meta["owner"]), file_id)
