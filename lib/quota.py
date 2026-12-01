"""
Paid API budget manager (Brave Search API, SerpAPI).

Paid providers have small monthly quotas, so every call must reserve a unit
here first. The reservation is an atomic UPDATE in Postgres, so it holds
across all uvicorn workers and the search bot process.

Rules:
- Each provider has a monthly cap (env, defaults keep ~10% of the real quota
  in reserve so the account never hits zero).
- The remaining monthly budget is spread evenly over the remaining days, so a
  busy morning cannot burn the whole month.
- Each purpose ("web", "media", "enrich") gets a share of the daily allowance.
- If the database is unreachable the answer is "no": we fail closed.
- A 401/402/429 from the provider pauses that provider until the next day.
- PAID_APIS=off disables every paid call (use it for local development).
"""
from __future__ import annotations

import asyncio
import calendar
import math
import os
import time
from datetime import date

from dotenv import load_dotenv

load_dotenv()

PROVIDERS: dict[str, dict] = {
    "brave": {
        "key_env": "BRAVE_API_KEY",
        "monthly_cap": int(os.getenv("BRAVE_MONTHLY_CAP", "900")),
        # web: first-time searches, media: image/video/news tabs the user opened (images use it on every new search)
        "shares": {"web": 0.6, "media": 0.4},
    },
    "serpapi": {
        "key_env": "SERPAPI_API_KEY",
        "monthly_cap": int(os.getenv("SERPAPI_MONTHLY_CAP", "250")),
        # enrich: weak / popular web queries, shopping: the Shopping tab, media: news.
        # events: concerts of a musician, asked when its panel is (re)built (every few days)
        "shares": {"enrich": 0.5, "shopping": 0.3, "media": 0.2, "web": 0.5, "events": 0.2},
    },
    "youcom": {
        "key_env": "YOUCOM_API_KEY",
        # The free tier is 100 calls a day; set the cap to what your plan allows.
        "monthly_cap": int(os.getenv("YOUCOM_MONTHLY_CAP", "3000")),
        # web: real searches (100 results a call), media: image and video tabs
        "shares": {"web": 0.5, "media": 0.5},
    },
}

# More accounts for the same API (SERPAPI_API_KEY_2, _3 ...) become their own
# budget ("serpapi_2" ...). Calls use the first account that still has budget
# today, so when one account's daily allowance is spent the next one takes over.
for _i in range(2, 10):
    if os.getenv(f"SERPAPI_API_KEY_{_i}", "").strip():
        PROVIDERS[f"serpapi_{_i}"] = {**PROVIDERS["serpapi"], "key_env": f"SERPAPI_API_KEY_{_i}"}


def group(provider: str) -> list[str]:
    """All accounts of one API, in the order they are used."""
    return [p for p in PROVIDERS if p == provider or p.startswith(provider + "_")]


_paused_until: dict[str, float] = {}
_month_used_cache: dict[tuple[str, date], tuple[float, int]] = {}
_table_ready = False
_table_lock = asyncio.Lock()


def paid_apis_enabled() -> bool:
    return os.getenv("PAID_APIS", "on").strip().lower() not in ("off", "0", "false", "no")


def serpapi_everywhere() -> bool:
    """Test mode: use SerpAPI on every real search (SERPAPI_EVERYWHERE=on)."""
    return os.getenv("SERPAPI_EVERYWHERE", "off").strip().lower() in ("on", "1", "true", "yes")


def search_deadline(default: float) -> float:
    try:
        return float(os.getenv("SEARCH_DEADLINE", "") or default)
    except ValueError:
        return default


def api_key(provider: str) -> str:
    return os.getenv(PROVIDERS[provider]["key_env"], "").strip()


def _available_one(provider: str) -> bool:
    if provider not in PROVIDERS or not paid_apis_enabled() or not api_key(provider):
        return False
    return _paused_until.get(provider, 0) <= time.time()


def available(provider: str) -> bool:
    """Cheap synchronous pre-check (no DB): some account has a key, isn't disabled or paused."""
    return any(_available_one(p) for p in group(provider))


async def acquire_key(provider: str, purpose: str, skip: tuple[str, ...] = ()) -> tuple[str, str] | None:
    """Reserve one call on the first account with budget left: (account, key) or None."""
    for p in group(provider):
        if p not in skip and _available_one(p) and await try_acquire(p, purpose):
            return p, api_key(p)
    return None


def pause(provider: str, seconds: float | None = None):
    """Stop using a provider for a while (quota exhausted, auth error, ...)."""
    if seconds is None:
        now = time.localtime()
        seconds = (24 - now.tm_hour) * 3600 - now.tm_min * 60  # until local midnight
    _paused_until[provider] = time.time() + max(60, seconds)
    print(f"[QUOTA] {provider} paused for {int(seconds)}s", flush=True)


async def _ensure_table(conn):
    global _table_ready
    if _table_ready:
        return
    async with _table_lock:
        if _table_ready:
            return
        from lib.db import run_ddl
        await run_ddl(conn, """
            CREATE TABLE IF NOT EXISTS api_quota_usage (
                provider TEXT NOT NULL,
                day DATE NOT NULL,
                purpose TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (provider, day, purpose)
            )
        """)
        _table_ready = True


async def _month_used_before_today(conn, provider: str, today: date) -> int:
    key = (provider, today)
    cached = _month_used_cache.get(key)
    if cached and time.time() - cached[0] < 600:
        return cached[1]
    first = today.replace(day=1)
    used = await conn.fetchval(
        "SELECT COALESCE(SUM(used), 0) FROM api_quota_usage "
        "WHERE provider = $1 AND day >= $2 AND day < $3",
        provider, first, today,
    )
    _month_used_cache[key] = (time.time(), int(used or 0))
    return int(used or 0)


async def try_acquire(provider: str, purpose: str) -> bool:
    """Reserve one paid call on this account. Returns False when the call must not be made."""
    if not _available_one(provider):
        return False
    cfg = PROVIDERS[provider]
    share = cfg["shares"].get(purpose)
    if not share:
        return False
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire(timeout=0.3) as conn:
            await _ensure_table(conn)
            today = await conn.fetchval("SELECT CURRENT_DATE")
            used_before = await _month_used_before_today(conn, provider, today)
            days_in_month = calendar.monthrange(today.year, today.month)[1]
            days_left = days_in_month - today.day + 1
            remaining = max(0, cfg["monthly_cap"] - used_before)
            daily = math.ceil(remaining / days_left) if remaining else 0
            purpose_limit = max(1, math.floor(daily * share)) if daily else 0
            if provider.startswith("serpapi") and serpapi_everywhere():
                daily = purpose_limit = remaining  # test mode: only the monthly cap applies
            if purpose_limit <= 0:
                return False
            await conn.execute(
                "INSERT INTO api_quota_usage (provider, day, purpose, used) VALUES ($1, $2, $3, 0) "
                "ON CONFLICT DO NOTHING",
                provider, today, purpose,
            )
            # Atomic: purpose limit and the provider's total daily limit.
            row = await conn.fetchval(
                """
                UPDATE api_quota_usage u SET used = used + 1
                WHERE provider = $1 AND day = $2 AND purpose = $3 AND used < $4
                  AND (SELECT COALESCE(SUM(used), 0) FROM api_quota_usage
                       WHERE provider = $1 AND day = $2) < $5
                RETURNING used
                """,
                provider, today, purpose, purpose_limit, daily,
            )
            return row is not None
    except Exception as e:
        print(f"[QUOTA] acquire failed for {provider}/{purpose}: {e}", flush=True)
        return False


async def status() -> dict:
    """Usage summary for the admin endpoint."""
    out: dict = {"paid_apis": paid_apis_enabled(), "providers": {}}
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire(timeout=1) as conn:
            await _ensure_table(conn)
            today = await conn.fetchval("SELECT CURRENT_DATE")
            for name, cfg in PROVIDERS.items():
                rows = await conn.fetch(
                    "SELECT day, purpose, used FROM api_quota_usage WHERE provider = $1 "
                    "AND day >= $2 ORDER BY day", name, today.replace(day=1))
                month_used = sum(r["used"] for r in rows)
                out["providers"][name] = {
                    "configured": bool(api_key(name)),
                    "monthly_cap": cfg["monthly_cap"],
                    "month_used": month_used,
                    "today": {r["purpose"]: r["used"] for r in rows if r["day"] == today},
                    "paused": _paused_until.get(name, 0) > time.time(),
                }
    except Exception as e:
        out["error"] = str(e)
    return out
