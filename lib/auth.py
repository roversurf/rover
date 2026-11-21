"""
Accounts, sessions and developer API keys (Postgres).

Security model:
- Passwords: scrypt (N=2^15, r=8, p=1) with a random 16-byte salt per user.
  Only "scrypt$N$r$p$salt$hash" is stored. Comparison is constant-time.
- Sessions: a random 32-byte token goes into an HttpOnly, Secure, SameSite=Lax
  cookie. The database keeps only its SHA-256, so a database leak does not
  leak live sessions. Sessions expire after 30 days and can be revoked.
- API keys: "rvr_" + 40 random characters, shown to the user exactly once.
  Stored as SHA-256 + an 8-character prefix for display.
- Login attempts are throttled per IP and per e-mail; error messages never
  reveal whether an e-mail is registered.
- Every query is parameterised.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict

SESSION_COOKIE = "rover_session"
SESSION_DAYS = 30
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,63}$")

_ready = False
_attempts: dict[str, list[float]] = defaultdict(list)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                            maxmem=128 * 1024 * 1024, dklen=32)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, digest = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=128 * 1024 * 1024, dklen=32)
        return hmac.compare_digest(got, base64.b64decode(digest))
    except Exception:
        return False


# A real-looking hash, used so unknown e-mails take as long as wrong passwords.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def validate_email(email: str) -> str | None:
    email = (email or "").strip().lower()
    return email if EMAIL_RE.match(email) else None


def password_problem(password: str) -> str | None:
    if len(password or "") < 10:
        return "password_too_short"
    if len(password) > 200:
        return "password_too_long"
    if password.lower() == password or password.upper() == password or not re.search(r"\d", password):
        return "password_too_weak"
    return None


def throttled(key: str, limit: int, window: float) -> bool:
    """True when `key` already made `limit` attempts within `window` seconds."""
    now = time.time()
    hits = [t for t in _attempts[key] if now - t < window]
    _attempts[key] = hits
    if len(hits) >= limit:
        return True
    hits.append(now)
    if len(_attempts) > 50000:
        for k in [k for k, v in _attempts.items() if not v or now - v[-1] > window]:
            _attempts.pop(k, None)
    return False


async def ensure_tables():
    global _ready
    if _ready:
        return
    from lib.db import Database, run_ddl
    pool = await Database.get_pool()
    async with pool.acquire() as conn:
        await run_ddl(conn, """
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                last_login_at TIMESTAMPTZ,
                storage_quota_bytes BIGINT NOT NULL DEFAULT 1073741824,
                disabled BOOLEAN NOT NULL DEFAULT FALSE
            );
            CREATE TABLE IF NOT EXISTS user_sessions (
                token_hash TEXT PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                expires_at TIMESTAMPTZ NOT NULL,
                ip TEXT,
                user_agent TEXT
            );
            CREATE INDEX IF NOT EXISTS user_sessions_user ON user_sessions (user_id);
            CREATE TABLE IF NOT EXISTS developer_keys (
                id BIGSERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                prefix TEXT NOT NULL,
                key_hash TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                last_used_at TIMESTAMPTZ,
                request_count BIGINT NOT NULL DEFAULT 0,
                revoked_at TIMESTAMPTZ
            );
            CREATE INDEX IF NOT EXISTS developer_keys_user ON developer_keys (user_id);
            -- 1 GB per user. It's a ceiling, not a reservation: the disk is shared
            -- and only what people actually upload takes space.
            ALTER TABLE users ALTER COLUMN storage_quota_bytes SET DEFAULT 1073741824;
        """)
    _ready = True


async def _conn():
    from lib.db import Database
    await ensure_tables()
    return await Database.get_pool()


async def create_user(email: str, name: str, password: str) -> int | None:
    pool = await _conn()
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "INSERT INTO users (email, name, password_hash) VALUES ($1, $2, $3) "
            "ON CONFLICT (email) DO NOTHING RETURNING id",
            email, name[:80], await asyncio.to_thread(hash_password, password))


async def authenticate(email: str, password: str) -> dict | None:
    pool = await _conn()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, email, name, password_hash, disabled FROM users WHERE email = $1", email)
    # scrypt takes ~0.1 s of CPU: run it off the event loop.
    if not row:
        await asyncio.to_thread(verify_password, password, _DUMMY_HASH)  # same timing as a wrong password
        return None
    if row["disabled"] or not await asyncio.to_thread(verify_password, password, row["password_hash"]):
        return None
    return {"id": row["id"], "email": row["email"], "name": row["name"]}


async def create_session(user_id: int, ip: str, ua: str) -> str:
    token = secrets.token_urlsafe(32)
    pool = await _conn()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO user_sessions (token_hash, user_id, expires_at, ip, user_agent) "
            "VALUES ($1, $2, now() + make_interval(days => $3), $4, $5)",
            sha256(token), user_id, SESSION_DAYS, ip[:64], (ua or "")[:300])
        await conn.execute("UPDATE users SET last_login_at = now() WHERE id = $1", user_id)
    return token


async def session_user(token: str | None) -> dict | None:
    if not token or len(token) > 100:
        return None
    pool = await _conn()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT u.id, u.email, u.name, u.created_at, u.storage_quota_bytes FROM user_sessions s "
            "JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = $1 AND s.expires_at > now() AND NOT u.disabled", sha256(token))
    return dict(row) if row else None


async def delete_session(token: str | None):
    if not token:
        return
    pool = await _conn()
    async with pool.acquire() as conn:
        await conn.execute("DELETE FROM user_sessions WHERE token_hash = $1", sha256(token))


async def create_api_key(user_id: int, name: str) -> dict:
    raw = "rvr_" + secrets.token_urlsafe(30).replace("-", "").replace("_", "")[:40]
    pool = await _conn()
    async with pool.acquire() as conn:
        count = await conn.fetchval(
            "SELECT count(*) FROM developer_keys WHERE user_id = $1 AND revoked_at IS NULL", user_id)
        if count >= 10:
            raise ValueError("too_many_keys")
        row = await conn.fetchrow(
            "INSERT INTO developer_keys (user_id, name, prefix, key_hash) VALUES ($1, $2, $3, $4) "
            "RETURNING id, name, prefix, created_at",
            user_id, (name or "Default")[:60], raw[:8], sha256(raw))
    return {**dict(row), "key": raw}


async def list_api_keys(user_id: int) -> list[dict]:
    pool = await _conn()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, name, prefix, created_at, last_used_at, request_count FROM developer_keys "
            "WHERE user_id = $1 AND revoked_at IS NULL ORDER BY created_at DESC", user_id)
    return [dict(r) for r in rows]


async def revoke_api_key(user_id: int, key_id: int) -> bool:
    pool = await _conn()
    async with pool.acquire() as conn:
        res = await conn.execute(
            "UPDATE developer_keys SET revoked_at = now() WHERE id = $1 AND user_id = $2 AND revoked_at IS NULL",
            key_id, user_id)
    return res.endswith(" 1")


async def check_api_key(raw: str | None) -> int | None:
    """Returns the key id when valid, and counts the request."""
    if not raw or not raw.startswith("rvr_") or len(raw) > 80:
        return None
    pool = await _conn()
    async with pool.acquire() as conn:
        return await conn.fetchval(
            "UPDATE developer_keys SET last_used_at = now(), request_count = request_count + 1 "
            "WHERE key_hash = $1 AND revoked_at IS NULL RETURNING id", sha256(raw))


async def delete_user(user_id: int, password: str) -> bool:
    """Deletes the account (sessions and API keys cascade). Requires the current password."""
    pool = await _conn()
    async with pool.acquire() as conn:
        stored = await conn.fetchval("SELECT password_hash FROM users WHERE id = $1", user_id)
        if not stored or not await asyncio.to_thread(verify_password, password, stored):
            return False
        await conn.execute("DELETE FROM users WHERE id = $1", user_id)
    return True
