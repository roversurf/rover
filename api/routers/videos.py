import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import search_pages
from api.models import VideoSearchResponse, VideoResult
from lib.constants import ADULT_DOMAINS, ADULT_KEYWORDS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio

router = APIRouter()


@router.get("/search/videos", response_model=VideoSearchResponse)
async def search_videos(
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None),
    duration: Optional[str] = Query(None, description="any|short|medium|long"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    safe_search: bool = Query(True),
):
    cache_key = build_key("vid", {"q": q, "page": page, "date": date_filter, "dur": duration, "region": region, "lang": language, "safe": safe_search})

    cached = await get_cached(cache_key)
    if cached is not None:
        if not should_refresh(cache_key):
            return VideoSearchResponse(**cached)
        if should_refresh(cache_key) and cache_key not in _pending_refresh:
            mark_refreshing(cache_key)
            async def _bg():
                try:
                    result = await _execute_video_search(q, page, date_filter, duration, region, language, safe_search)
                    await set_cached(cache_key, result.model_dump())
                except Exception:
                    pass
                finally:
                    mark_refreshed(cache_key)
            asyncio.create_task(_bg())
            return VideoSearchResponse(**cached)

    result = await _execute_video_search(q, page, date_filter, duration, region, language, safe_search)
    await set_cached(cache_key, result.model_dump())
    return result


async def _execute_video_search(q, page, date_filter, duration, region, language, safe_search):
    start_time = time.time()

    offset = (page - 1) * 30

    extra_filters = []
    if safe_search:
        extra_filters.append({
            "bool": {
                "must_not": [
                    {"terms": {"domain": ADULT_DOMAINS}},
                ]
            }
        })

    es_result = await search_pages(
        query=q, 
        offset=0, 
        size=100, 
        date_filter=date_filter, 
        region=region, 
        language=language,
        extra_filters=extra_filters if extra_filters else None
    )
    page_ids = [hit["page_id"] for hit in es_result["hits"]]

    if not page_ids:
        took = (time.time() - start_time) * 1000
        return VideoSearchResponse(query=q, results=[], total_results=0, took_ms=round(took, 2))

    duration_clause = ""
    if duration and duration != "any":
        safe_numeric = "v.duration ~ '^[0-9]+$'"
        if duration == "short":
            duration_clause = f" AND ({safe_numeric} AND CAST(v.duration AS INTEGER) < 240)"
        elif duration == "medium":
            duration_clause = f" AND ({safe_numeric} AND CAST(v.duration AS INTEGER) BETWEEN 240 AND 1200)"
        elif duration == "long":
            duration_clause = f" AND ({safe_numeric} AND CAST(v.duration AS INTEGER) > 1200)"

    safe_clause = ""
    if safe_search:
        adult_sql = "|".join(ADULT_KEYWORDS)
        safe_clause = f" AND v.title !~* '\\y({adult_sql})\\y'"

    ilike_pattern = f"%{q}%"
    results = []
    async with get_db_connection() as conn:
        query_sql = f"""
            SELECT DISTINCT ON (v.url) v.url, v.title, v.thumbnail_url, v.duration, p.url as page_url
            FROM videos v
            JOIN pages p ON v.page_id = p.id
            WHERE (v.page_id = ANY($1::int[]) OR v.title ILIKE $2){duration_clause}{safe_clause}
            ORDER BY v.url
            LIMIT 30 OFFSET $3
        """
        rows = await conn.fetch(query_sql, page_ids, ilike_pattern, offset)

        count_sql = f"""
            SELECT COUNT(DISTINCT v.url)
            FROM videos v
            WHERE (v.page_id = ANY($1::int[]) OR v.title ILIKE $2){duration_clause}{safe_clause}
        """
        total_count = await conn.fetchval(count_sql, page_ids, ilike_pattern) or 0

        for row in rows:
            results.append(VideoResult(
                url=row['url'],
                title=row['title'] or "Untitled Video",
                thumbnail_url=row['thumbnail_url'],
                page_url=row['page_url'],
                duration=row['duration'] or None
            ))

    took = (time.time() - start_time) * 1000
    return VideoSearchResponse(query=q, results=results, total_results=total_count, took_ms=round(took, 2))
