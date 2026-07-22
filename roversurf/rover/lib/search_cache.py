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
        return entry["data"]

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


async def set_cached(cache_key: str, data: dict):
    _memory_cache[cache_key] = {"data": data, "ts": time.time()}
    _evict_if_needed()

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
