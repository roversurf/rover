"""
rover_search_bot: fills the search cache before people search.

It uses free engines only (never Brave or SerpAPI), so it can run all day.
Work comes from a Postgres queue fed by:
  - popular queries whose cached results are getting old
  - related searches / PAA questions found by SerpAPI enrichment
  - Google Trends daily trending searches (free RSS)
  - a small seed list

It starts automatically with the API (one instance across all workers,
guarded by a Postgres advisory lock) and can also run on its own:
    python tools/daemon/rover_search_bot.py
Set SEARCH_BOT=off in .env to disable the automatic start.
"""
from __future__ import annotations

import asyncio
import os
import re
import time

import httpx

LOCK_ID = 7_314_002          # pg advisory lock: one bot at a time
# The free engines are scraped from the same IP as real users' searches, so the
# bot must stay far below what gets that IP blocked: one search per 45 s.
INTERVAL = float(os.getenv("SEARCH_BOT_INTERVAL", "45"))
BACKOFF = 600   # pause when the engines look unhealthy (blocked / failing)
REFILL_EVERY = 600
TRENDS_GEOS = [g.strip() for g in os.getenv("SEARCH_BOT_TRENDS", "TR").split(",") if g.strip()]

SEED = [
    "hava durumu", "dolar kuru", "euro kuru", "altın fiyatları", "bitcoin", "son dakika",
    "youtube", "gmail", "whatsapp web", "google translate", "netflix", "instagram",
    "python", "javascript", "react", "chatgpt", "linux", "github",
    "weather", "news", "world cup", "premier league", "süper lig", "e-devlet",
]

_pending: list[tuple[str, str, str | None, int, str]] = []
_started = False


def enabled() -> bool:
    return os.getenv("SEARCH_BOT", "on").strip().lower() not in ("off", "0", "false", "no")


def suggest_queries(queries: list[str], region: str = "global", language: str | None = None,
                    priority: int = 3, reason: str = "related"):
    """Called from request handlers; buffered and written by the bot loop."""
    for q in queries or []:
        q = (q or "").strip()
        if 1 < len(q) <= 120:
            _pending.append((q.lower(), (region or "global").lower(), language, priority, reason))
    del _pending[:-2000]


async def _ensure_table(conn):
    from lib.db import run_ddl
    await run_ddl(conn, """
        CREATE TABLE IF NOT EXISTS search_bot_queue (
            query TEXT NOT NULL,
            region TEXT NOT NULL DEFAULT 'global',
            language TEXT,
            priority INT NOT NULL DEFAULT 1,
            reason TEXT,
            added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            done_at TIMESTAMPTZ,
            PRIMARY KEY (query, region)
        );
        CREATE INDEX IF NOT EXISTS search_bot_queue_next ON search_bot_queue (priority DESC, added_at);
    """)


async def _enqueue(conn, items):
    if not items:
        return
    await conn.executemany(
        """
        INSERT INTO search_bot_queue (query, region, language, priority, reason)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (query, region) DO UPDATE SET
            priority = GREATEST(search_bot_queue.priority, EXCLUDED.priority),
            added_at = CASE WHEN search_bot_queue.done_at IS NOT NULL
                             AND search_bot_queue.done_at < now() - interval '6 hours'
                            THEN now() ELSE search_bot_queue.added_at END,
            done_at = CASE WHEN search_bot_queue.done_at < now() - interval '6 hours'
                           THEN NULL ELSE search_bot_queue.done_at END
        """, items)


async def _trending(geo: str) -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=8, headers={"User-Agent": "Mozilla/5.0"}) as c:
            r = await c.get("https://trends.google.com/trending/rss", params={"geo": geo})
            if r.status_code != 200:
                return []
            titles = re.findall(r"<item>\s*<title>(.*?)</title>", r.text, re.S)
            return [re.sub(r"<!\[CDATA\[|\]\]>", "", t).strip() for t in titles][:30]
    except Exception:
        return []


async def _refill(conn):
    items = [(q, "global", None, 1, "seed") for q in SEED]
    rows = await conn.fetch(
        "SELECT query FROM rover_cache WHERE ns = 'web' AND hits >= 2 "
        "AND fetched_at < now() - interval '25 minutes' ORDER BY hits DESC LIMIT 100")
    items += [(r["query"].lower(), "global", None, 5, "popular") for r in rows]
    rows = await conn.fetch(
        "SELECT data->'related_searches' AS rel FROM rover_cache WHERE ns = 'web' "
        "AND enriched_at > now() - interval '2 days' ORDER BY hits DESC LIMIT 50")
    for r in rows:
        import json
        rel = r["rel"]
        rel = json.loads(rel) if isinstance(rel, str) else (rel or [])
        items += [(q.lower(), "global", None, 2, "related") for q in rel[:6] if isinstance(q, str)]
    for geo in TRENDS_GEOS:
        items += [(t.lower(), "global", None, 4, f"trend-{geo}") for t in await _trending(geo)]
    await _enqueue(conn, items)


async def _next(conn):
    return await conn.fetchrow(
        """
        UPDATE search_bot_queue SET done_at = now()
        WHERE (query, region) = (
            SELECT query, region FROM search_bot_queue
            WHERE done_at IS NULL OR done_at < now() - interval '6 hours'
            ORDER BY priority DESC, added_at LIMIT 1
            FOR UPDATE SKIP LOCKED)
        RETURNING query, region, language, reason
        """)


def _engines_healthy() -> bool:
    """At least three hot engines usable and not in a failure streak."""
    from metasearch import live
    ok = [n for n, (_, hot) in live.ENGINES.items()
          if hot and live.health.usable(n) and live.health.fails.get(n, 0) < 2]
    return len(ok) >= 3


async def run_forever():
    """Runs until cancelled. Returns immediately if another bot holds the lock."""
    global _started
    if _started or not enabled():
        return
    _started = True
    from lib.db import Database
    from lib import cache
    from api.routers import web

    pool = await Database.get_pool()
    lock_conn = await pool.acquire()
    try:
        if not await lock_conn.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_ID):
            return  # another worker / process is the bot
        print("[BOT] rover_search_bot started", flush=True)
        await cache.ensure_table()
        async with pool.acquire() as conn:
            await _ensure_table(conn)
        last_refill = 0.0
        while True:
            try:
                async with pool.acquire(timeout=5) as conn:
                    if _pending:
                        batch = list(_pending)
                        _pending.clear()
                        await _enqueue(conn, batch)
                    if time.time() - last_refill > REFILL_EVERY:
                        await _refill(conn)
                        last_refill = time.time()
                    job = await _next(conn)
                if job and not _engines_healthy():
                    print(f"[BOT] engines unhealthy, pausing {BACKOFF}s", flush=True)
                    await asyncio.sleep(BACKOFF)
                    continue
                if job:
                    n = await web.prefill(job["query"], job["region"], job["language"])
                    print(f"[BOT] {job['reason']}: {job['query']!r} -> {n}", flush=True)
                    await asyncio.sleep(INTERVAL)
                else:
                    await asyncio.sleep(30)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[BOT] error: {e}", flush=True)
                await asyncio.sleep(30)
    finally:
        try:
            await lock_conn.execute("SELECT pg_advisory_unlock($1)", LOCK_ID)
        except Exception:
            pass
        await pool.release(lock_conn)
        _started = False
