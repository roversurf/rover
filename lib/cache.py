"""
Two-level result cache shared by every uvicorn worker.

L1: a small in-process dict (microseconds), refreshed from L2 every L1_TTL.
L2: one Postgres table (a primary-key lookup on localhost is ~1 ms).

The search routes use stale-while-revalidate: whatever is cached is returned
immediately, and if it is older than the route's freshness window a single
background refresh runs (claim_refresh makes sure only one worker does it).
The next search then shows the refreshed results.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable

L1_MAX = 4000
L1_TTL = 45.0  # seconds before a worker re-reads L2 (picks up other workers' refreshes)

_l1: "OrderedDict[str, tuple[float, dict]]" = OrderedDict()
_hits: dict[tuple[str, str], int] = {}
_inflight: dict[str, asyncio.Future] = {}
_ready = False
_ready_lock = asyncio.Lock()
_flusher: asyncio.Task | None = None


def make_key(ns: str, *parts: Any) -> str:
    raw = "|".join(str(p or "").strip().lower() for p in parts)
    return hashlib.sha256(f"{ns}|{raw}".encode()).hexdigest()[:40]


async def _pool():
    from lib.db import Database
    return await Database.get_pool()


async def ensure_table():
    global _ready
    if _ready:
        return
    async with _ready_lock:
        if _ready:
            return
        pool = await _pool()
        from lib.db import run_ddl
        async with pool.acquire() as conn:
            await run_ddl(conn, """
                CREATE TABLE IF NOT EXISTS rover_cache (
                    ns TEXT NOT NULL,
                    key TEXT NOT NULL,
                    query TEXT NOT NULL,
                    data JSONB NOT NULL,
                    quality INT NOT NULL DEFAULT 0,
                    hits INT NOT NULL DEFAULT 0,
                    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    enriched_at TIMESTAMPTZ,
                    last_hit TIMESTAMPTZ NOT NULL DEFAULT now(),
                    refreshing_until TIMESTAMPTZ,
                    PRIMARY KEY (ns, key)
                );
                CREATE INDEX IF NOT EXISTS rover_cache_popular ON rover_cache (ns, hits DESC);
                CREATE INDEX IF NOT EXISTS rover_cache_query ON rover_cache (ns, query);
            """)
        _ready = True


L1_TTL_YOUNG = 3.0  # an entry written in the last 2 minutes is still being completed in the background


def _l1_get(k: str) -> dict | None:
    item = _l1.get(k)
    if not item:
        return None
    ts, entry = item
    # Young entries are updated by background steps, possibly in another worker:
    # re-read them from Postgres every few seconds instead of every 45.
    ttl = L1_TTL_YOUNG if time.time() - entry.get("fetched_at", 0) < 120 else L1_TTL
    if time.time() - ts > ttl:
        return None
    _l1.move_to_end(k)
    return entry


def _l1_put(k: str, entry: dict):
    _l1[k] = (time.time(), entry)
    _l1.move_to_end(k)
    while len(_l1) > L1_MAX:
        _l1.popitem(last=False)


async def get(ns: str, key: str, timeout: float = 0.25, fresh: bool = False) -> dict | None:
    """Returns {"data", "age", "enriched_age", "hits", "quality"} or None.
    fresh=True skips this worker's memory copy (another worker may have just updated L2)."""
    k = f"{ns}:{key}"
    entry = None if fresh else _l1_get(k)
    if entry is not None:
        return _with_age(entry)
    try:
        await ensure_table()
        pool = await _pool()
        async with pool.acquire(timeout=timeout) as conn:
            row = await asyncio.wait_for(conn.fetchrow(
                "SELECT data, quality, hits, EXTRACT(EPOCH FROM fetched_at) AS f, "
                "EXTRACT(EPOCH FROM enriched_at) AS e FROM rover_cache WHERE ns = $1 AND key = $2",
                ns, key), timeout)
    except Exception as e:
        print(f"[CACHE] L2 read failed ({ns}): {e}", flush=True)
        return None
    if not row:
        return None
    data = row["data"]
    if isinstance(data, str):
        data = json.loads(data)
    entry = {"data": data, "fetched_at": float(row["f"]), "enriched_at": float(row["e"]) if row["e"] else None,
             "hits": row["hits"], "quality": row["quality"]}
    _l1_put(k, entry)
    return _with_age(entry)


def _with_age(entry: dict) -> dict:
    now = time.time()
    return {**entry, "age": now - entry["fetched_at"],
            "enriched_age": (now - entry["enriched_at"]) if entry.get("enriched_at") else None}


async def put(ns: str, key: str, query: str, data: dict, quality: int, enriched: bool = False):
    """Store a result set. Never raises: a failed write must not break a search."""
    now = time.time()
    k = f"{ns}:{key}"
    old = _l1.get(k)
    enriched_at = now if enriched else (old[1].get("enriched_at") if old else None)
    _l1_put(k, {"data": data, "fetched_at": now, "enriched_at": enriched_at,
                "hits": old[1].get("hits", 0) if old else 0, "quality": quality})
    try:
        await ensure_table()
        pool = await _pool()
        async with pool.acquire(timeout=2) as conn:
            await conn.execute(
                """
                INSERT INTO rover_cache (ns, key, query, data, quality, fetched_at, enriched_at)
                VALUES ($1, $2, $3, $4::jsonb, $5, now(), CASE WHEN $6 THEN now() END)
                ON CONFLICT (ns, key) DO UPDATE SET
                    data = EXCLUDED.data, quality = EXCLUDED.quality, fetched_at = now(),
                    enriched_at = CASE WHEN $6 THEN now() ELSE rover_cache.enriched_at END,
                    refreshing_until = NULL
                """,
                ns, key, query[:500], json.dumps(data, default=str), quality, enriched)
    except Exception as e:
        print(f"[CACHE] L2 write failed ({ns}): {e}", flush=True)


async def claim_refresh(ns: str, key: str, seconds: int = 60) -> bool:
    """True for exactly one caller (across workers) until the refresh finishes or expires."""
    k = f"refresh:{ns}:{key}"
    if k in _inflight:
        return False
    try:
        await ensure_table()
        pool = await _pool()
        async with pool.acquire(timeout=0.5) as conn:
            ok = await conn.fetchval(
                "UPDATE rover_cache SET refreshing_until = now() + make_interval(secs => $3) "
                "WHERE ns = $1 AND key = $2 AND (refreshing_until IS NULL OR refreshing_until < now()) "
                "RETURNING true", ns, key, float(seconds))
            return bool(ok)
    except Exception:
        return False


def note_hit(ns: str, key: str):
    """Count a cache hit; flushed to Postgres in batches (no write per request)."""
    _hits[(ns, key)] = _hits.get((ns, key), 0) + 1
    _start_flusher()


def _start_flusher():
    global _flusher
    if _flusher is None or _flusher.done():
        try:
            _flusher = asyncio.get_running_loop().create_task(_flush_loop())
        except RuntimeError:
            pass


async def _flush_loop():
    while True:
        await asyncio.sleep(10)
        if not _hits:
            continue
        batch = list(_hits.items())
        _hits.clear()
        try:
            pool = await _pool()
            async with pool.acquire(timeout=2) as conn:
                await conn.executemany(
                    "UPDATE rover_cache SET hits = hits + $3, last_hit = now() WHERE ns = $1 AND key = $2",
                    [(ns, key, n) for (ns, key), n in batch])
        except Exception as e:
            print(f"[CACHE] hit flush failed: {e}", flush=True)


async def single_flight(key: str, factory: Callable[[], Awaitable[Any]]) -> Any:
    """Concurrent identical requests in this worker share one execution."""
    fut = _inflight.get(key)
    if fut is not None:
        return await asyncio.shield(fut)
    loop = asyncio.get_running_loop()
    fut = loop.create_future()
    _inflight[key] = fut
    try:
        result = await factory()
        fut.set_result(result)
        return result
    except BaseException as e:
        fut.set_exception(e)
        fut.exception()  # mark retrieved
        raise
    finally:
        _inflight.pop(key, None)


async def popular(ns: str, limit: int = 50, min_hits: int = 2) -> list[str]:
    try:
        pool = await _pool()
        async with pool.acquire(timeout=2) as conn:
            rows = await conn.fetch(
                "SELECT query FROM rover_cache WHERE ns = $1 AND hits >= $2 "
                "ORDER BY hits DESC LIMIT $3", ns, min_hits, limit)
            return [r["query"] for r in rows]
    except Exception:
        return []
