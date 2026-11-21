import time
import json
import hashlib
import asyncio
from typing import Optional

_memory_cache: dict[str, dict] = {}

STALE_TTL = 300
MAX_MEMORY_ENTRIES = 5000

_pending_refresh: set[str] = set()


def _build_cache_key(q: str, page: int, date_filter: str, from_date: str, to_date: str,
                      mode: str, sort: str, region: str, language: str,
                      lens_sites: str, lens_exclude_sites: str, lens_keywords: str,
                      lens_exclude_keywords: str, lens_file_type: str, lens_region: str) -> str:
    raw = "|".join([
        q.lower().strip(),
        str(page),
        date_filter or "",
        from_date or "",
        to_date or "",
        mode or "",
        sort or "relevance",
        region or "",
        language or "",
        lens_sites or "",
        lens_exclude_sites or "",
        lens_keywords or "",
        lens_exclude_keywords or "",
        lens_file_type or "",
        lens_region or "",
    ])
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


async def _ensure_table():
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS search_cache (
                    cache_key TEXT PRIMARY KEY,
                    query TEXT NOT NULL,
                    response_data JSONB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
    except Exception as e:
        print(f"[HOTCACHE] Error ensuring table: {e}", flush=True)


async def get_cached(cache_key: str) -> Optional[dict]:
    entry = _memory_cache.get(cache_key)
    if entry:
        if entry["data"].get("took_ms", 0) > 60000:
            _memory_cache.pop(cache_key, None)
            return None
        return entry["data"]
    return None


async def get_cached_any(cache_key: str) -> Optional[dict]:
    entry = await get_cached(cache_key)
    if entry:
        return entry
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT response_data FROM search_cache WHERE cache_key = $1",
                cache_key
            )
            if row:
                data = json.loads(row["response_data"]) if isinstance(row["response_data"], str) else row["response_data"]
                if data.get("took_ms", 0) > 60000:
                    return None
                _memory_cache[cache_key] = {"data": data, "ts": time.time()}
                _evict_if_needed()
                return data
    except Exception as e:
        print(f"[HOTCACHE] DB read error: {e}", flush=True)
    return None


def is_stale(cache_key: str) -> bool:
    entry = _memory_cache.get(cache_key)
    if not entry:
        return True
    return (time.time() - entry["ts"]) >= STALE_TTL


async def _write_cache_to_db(cache_key: str, data: dict):
    """Fire-and-forget DB write — never blocks the search response."""
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO search_cache (cache_key, query, response_data, created_at, updated_at)
                VALUES ($1, $2, $3::jsonb, NOW(), NOW())
                ON CONFLICT (cache_key) DO UPDATE
                SET response_data = EXCLUDED.response_data,
                    updated_at = NOW()
            """, cache_key, data.get("query", ""), json.dumps(data))
    except Exception as e:
        print(f"[HOTCACHE] DB write error: {e}", flush=True)


def set_cached(cache_key: str, data: dict):
    """Write to memory instantly and fire DB write in background."""
    _memory_cache[cache_key] = {"data": data, "ts": time.time()}
    _evict_if_needed()
    # Background task — never awaited, never blocks the response
    asyncio.create_task(_write_cache_to_db(cache_key, data))


def _evict_if_needed():
    if len(_memory_cache) <= MAX_MEMORY_ENTRIES:
        return
    sorted_keys = sorted(_memory_cache.keys(), key=lambda k: _memory_cache[k]["ts"])
    to_remove = len(_memory_cache) - MAX_MEMORY_ENTRIES + 500
    for k in sorted_keys[:to_remove]:
        _memory_cache.pop(k, None)


def should_refresh(cache_key: str) -> bool:
    if cache_key in _pending_refresh:
        return False
    return is_stale(cache_key)


def mark_refreshing(cache_key: str):
    _pending_refresh.add(cache_key)


def mark_refreshed(cache_key: str):
    _pending_refresh.discard(cache_key)


def build_key(prefix: str, params: dict) -> str:
    raw = prefix + "|" + "|".join(str(params.get(k, "") or "") for k in sorted(params.keys()))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


WARM_QUERIES = [
    "trump", "biden", "erdogan", "rust", "golang", "python",
    "javascript", "react", "nodejs", "linux", "windows",
    "world news", "technology", "sports", "economy",
    "ataturk", "jahrein", "enver", "yazilim",
    "hava durumu", "doviz kuru", "altin fiyati",
]


async def warm_cache_on_startup():
    import asyncio as _aio
    from api.routers.web import _execute_search, _build_cache_key
    async def _warm_one(q: str):
        try:
            ck = _build_cache_key(q, 1, "", "", "", "", "relevance", "", "", "", "", "", "", "", "")
            existing = await get_cached_any(ck)
            if existing:
                return
            zero_f = _aio.get_event_loop().time()
            result = await _execute_search(
                q, 1, None, None, None, None, "relevance", True,
                None, None, None, "1", None, None, None, None, None, None,
                [], [], 0
            )
            set_cached(ck, result.model_dump())
            print(f"[HOTCACHE] warmed: {q}", flush=True)
        except Exception as e:
            print(f"[HOTCACHE] warm error for {q}: {e}", flush=True)

    sem = _aio.Semaphore(1)
    async def _warm_with_sem(q):
        async with sem:
            await _warm_one(q)
            await _aio.sleep(1.0)

    print("[HOTCACHE] Warming cache for popular queries...", flush=True)
    await _aio.gather(*[_warm_with_sem(q) for q in WARM_QUERIES])
    print("[HOTCACHE] Cache warming complete.", flush=True)
