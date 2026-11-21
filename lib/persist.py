"""
Background writer: stores external results in Postgres (pages) and
Elasticsearch so they become part of Rover's own index.

Searches only enqueue; one task per process writes in batches. The queue is
bounded, so a slow or crashed Elasticsearch can never pile up memory or
slow down searches (overflow is dropped; the pages come back later).
Results from non-storable sources (Brave) are rejected here as a last guard.
"""
from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime

from metasearch.live import NON_STORABLE

_queue: asyncio.Queue | None = None
_worker: asyncio.Task | None = None
_seen: dict[str, float] = {}
MAX_QUEUE = 5000
BATCH = 200


def enqueue(results: list[dict]):
    global _queue, _worker
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _queue is None:
        _queue = asyncio.Queue(maxsize=MAX_QUEUE)
    if _worker is None or _worker.done():
        _worker = loop.create_task(_run())
    now = loop.time()
    for r in results:
        srcs = r.get("sources") or [r.get("source", "")]
        if all(s in NON_STORABLE for s in srcs):
            continue
        url = r.get("url")
        if not url or not r.get("title"):
            continue
        if now - _seen.get(url, -1e9) < 3600:  # written within the last hour
            continue
        _seen[url] = now
        try:
            _queue.put_nowait(r)
        except asyncio.QueueFull:
            break
    if len(_seen) > 50000:
        cutoff = now - 3600
        for u in [u for u, t in _seen.items() if t < cutoff]:
            _seen.pop(u, None)


async def _run():
    while True:
        first = await _queue.get()
        batch = [first]
        await asyncio.sleep(1.5)  # let a batch build up
        while len(batch) < BATCH and not _queue.empty():
            batch.append(_queue.get_nowait())
        try:
            await _write(batch)
        except Exception as e:
            print(f"[PERSIST] batch failed: {e}", flush=True)


async def _write(batch: list[dict]):
    from lib.db import Database
    from lib.search_engine import bulk_index_pages
    rows = []
    # One row per URL: Postgres rejects an upsert that touches the same row twice.
    batch = list({r["url"][:2000]: r for r in batch}.values())
    for r in batch:
        snippet = (r.get("snippet") or "")[:1000]
        srcs = [s for s in (r.get("sources") or [r.get("source", "")]) if s not in NON_STORABLE]
        rows.append((r["url"][:2000], r["title"][:500], snippet,
                     hashlib.md5(snippet.encode()).hexdigest(), ",".join(srcs)[:100] or None))
    pool = await Database.get_pool()
    async with pool.acquire(timeout=5) as conn:
        ids = await conn.fetch(
            """
            INSERT INTO pages (url, title, description, content, content_hash, http_status, crawled_at, other_engine)
            SELECT u, t, d, d, h, 200, NOW(), e
            FROM unnest($1::text[], $2::text[], $3::text[], $4::text[], $5::text[]) AS x(u, t, d, h, e)
            ON CONFLICT (url) DO UPDATE SET
                title = EXCLUDED.title,
                description = CASE WHEN length(EXCLUDED.description) > length(COALESCE(pages.description, ''))
                                   THEN EXCLUDED.description ELSE pages.description END,
                crawled_at = NOW(),
                other_engine = COALESCE(pages.other_engine, EXCLUDED.other_engine)
            RETURNING id, url, title, description, other_engine
            """,
            [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows],
            [r[3] for r in rows], [r[4] for r in rows])
    docs = [{"page_id": row["id"], "url": row["url"], "title": row["title"],
             "description": row["description"], "content": row["description"],
             "crawled_at": datetime.now(), "http_status": 200, "price": None,
             "other_engine": row["other_engine"]} for row in ids]
    if docs:
        await bulk_index_pages(docs)
