import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import search_pages
from api.models import VideoSearchResponse, VideoResult
from lib.constants import ADULT_DOMAINS, ADULT_KEYWORDS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio
import logging
import os

import logging
import os

try:
    from metasearch.engines.braveapi import brave_video_search
except ImportError as e:
    brave_video_search = None
    os.makedirs("logs", exist_ok=True)
    with open("logs/braveapi.log", "a") as f:
        f.write(f"ImportError in videos.py: {e}\n")

os.makedirs("logs", exist_ok=True)
router_logger = logging.getLogger("videos_router")
router_logger.setLevel(logging.DEBUG)
if not router_logger.handlers:
    fh = logging.FileHandler("logs/braveapi.log")
    fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    router_logger.addHandler(fh)

import re

router = APIRouter()


def get_high_res_thumbnail(url: str, thumb_url: Optional[str] = None) -> str:
    if url:
        yt_match = re.search(r'(?:youtu\.be/|youtube\.com/(?:embed/|v/|watch\?v=|watch\?.+&v=|shorts/))([^&?/#]+)', url)
        if yt_match:
            yt_id = yt_match.group(1)
            return f"https://i.ytimg.com/vi/{yt_id}/hqdefault.jpg"

    if thumb_url and "ytimg.com" in thumb_url:
        yt_id_match = re.search(r'/vi/([^/]+)/', thumb_url)
        if yt_id_match:
            return f"https://i.ytimg.com/vi/{yt_id_match.group(1)}/hqdefault.jpg"
        return re.sub(r'/(default|mqdefault|sddefault)\.jpg', '/hqdefault.jpg', thumb_url)

    return thumb_url or ""


@router.get("/search/videos", response_model=VideoSearchResponse)
async def search_videos(
    q: str = Query(..., min_length=1, max_length=500),
    page: int = Query(1, ge=1, le=20),
    date_filter: Optional[str] = Query(None),
    duration: Optional[str] = Query(None, description="any|short|medium|long"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    safe_search: bool = Query(False),
    active: int = Query(0, description="1 when the user is looking at the Videos tab"),
):
    from lib import media_search

    async def rover():
        r = await _execute_video_search(q, 1, date_filter, duration, region, language, safe_search)
        return [{**x.model_dump(), "source": "rover"} for x in r.results]

    out = await media_search.search("vid", q.strip(), region, safe_search, page, bool(active), rover)
    results = []
    for v in out["results"]:
        if duration and duration != "any" and not _duration_ok(v.get("duration"), duration):
            continue
        results.append(VideoResult(
            url=v["url"], title=v.get("title") or "Untitled", page_url=v.get("page_url") or v["url"],
            thumbnail_url=get_high_res_thumbnail(v["url"], v.get("thumbnail_url") or ""),
            duration=v.get("duration"), publisher=v.get("publisher"), date=v.get("date"),
            views=v.get("views"), source=v.get("source"),
        ))
    return VideoSearchResponse(query=q, results=results, total_results=out["total"], took_ms=out["took_ms"])


def _duration_ok(d: Optional[str], want: str) -> bool:
    if not d:
        return True
    try:
        parts = [int(p) for p in str(d).split(":")]
        secs = 0
        for p in parts:
            secs = secs * 60 + p
    except Exception:
        return True
    return {"short": secs < 240, "medium": 240 <= secs <= 1200, "long": secs > 1200}.get(want, True)


async def _execute_video_search(q, page, date_filter, duration, region, language, safe_search):
    router_logger.info(f"[EXECUTE_VIDEO_SEARCH START] q='{q}', safe_search={safe_search}")
    start_time = time.time()
    offset = (page - 1) * 30

    async def fetch_brave():
        if brave_video_search:
            try:
                router_logger.info(f"[VIDEOS BRAVE] Calling brave_video_search(query='{q}', safe_search={safe_search})")
                res = await asyncio.to_thread(brave_video_search, query=q, region=region or "global", count=30, safe_search=safe_search, debug=True)
                router_logger.info(f"[VIDEOS BRAVE SUCCESS] Received {len(res)} items from Brave API")
                return res
            except Exception as e:
                router_logger.error(f"[VIDEOS BRAVE ERROR] {e}", exc_info=True)
        else:
            router_logger.error("[VIDEOS BRAVE] brave_video_search is None (ImportError)")
        return []

    brave_task = asyncio.create_task(fetch_brave())

    extra_filters = []
    if safe_search:
        extra_filters.append({
            "bool": {
                "must_not": [
                    {"terms": {"domain": ADULT_DOMAINS}},
                ]
            }
        })

    es_result = {"hits": [], "total": 0}

    async def _fetch_es_vid():
        try:
            router_logger.info("videos.py: Starting ES search_pages")
            r = await asyncio.wait_for(
                search_pages(
                    query=q, offset=0, size=100,
                    date_filter=date_filter, region=region, language=language,
                    extra_filters=extra_filters if extra_filters else None
                ),
                timeout=1.0
            )
            router_logger.info(f"videos.py: ES returned {len(r.get('hits', []))} hits")
            return r
        except asyncio.TimeoutError:
            router_logger.error("videos.py: ES query timed out (took > 1.0s)")
        except Exception as e:
            router_logger.error(f"videos.py: ES error: {e}", exc_info=True)
        return {"hits": [], "total": 0}

    es_task = asyncio.create_task(_fetch_es_vid())
    router_logger.info("videos.py: ES task started in background")

    results = []
    total_count = 0
    router_logger.info("videos.py: Starting DB fetch in parallel with ES")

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

    async def _db_fetch():
        async with get_db_connection() as conn:
            await conn.execute("SET statement_timeout = 1500;") # 1.5s max
            where_clause = f"(v.title ILIKE $1 OR p.title ILIKE $1 OR v.url ILIKE $1){duration_clause}{safe_clause}"
            params = [ilike_pattern, offset]
            limit_param_idx = len(params)
            query_sql = f"""
                SELECT DISTINCT ON (v.url) v.url, v.title, v.thumbnail_url, v.duration, p.url as page_url
                FROM videos v
                JOIN pages p ON v.page_id = p.id
                WHERE {where_clause}
                ORDER BY v.url
                LIMIT 30 OFFSET ${limit_param_idx}
            """
            r = await conn.fetch(query_sql, *params)
            return r, len(r)

    db_task = asyncio.create_task(_db_fetch())
    router_logger.info("videos.py: DB task started, awaiting ES+DB in parallel")
    await asyncio.gather(es_task, db_task, return_exceptions=True)
    if not es_task.cancelled() and not es_task.exception():
        es_result = es_task.result() or {"hits": [], "total": 0}
    rows = []
    try:
        rows, total_count = db_task.result()
        router_logger.info(f"videos.py: DB returned {len(rows)} rows, total_count={total_count}")
        for row in rows:
            results.append(VideoResult(
                url=row['url'],
                title=row['title'] or "Untitled Video",
                thumbnail_url=get_high_res_thumbnail(row['url'], row['thumbnail_url']),
                page_url=row['page_url'],
                duration=row['duration'] or None
            ))
        router_logger.info(f"videos.py: Finished row processing, results len: {len(results)}")
    except Exception as e:
        router_logger.error(f"videos.py: DB error: {e}", exc_info=True)

    # Fallback: Extract video hits from ES results if DB returns 0 videos
    if not results and es_result and "hits" in es_result:
        router_logger.info("videos.py: DB yielded 0, falling back to ES hits")
        for hit in es_result["hits"]:
            u = hit.get("url", "")
            u_lower = u.lower()
            if any(dom in u_lower for dom in ["youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "tiktok.com", "video"]) or u_lower.endswith((".mp4", ".webm")):
                results.append(VideoResult(
                    url=u,
                    title=hit.get("title") or q,
                    thumbnail_url=get_high_res_thumbnail(u, hit.get("image") or hit.get("og_image")),
                    page_url=u,
                    duration=None
                ))
        if results:
            total_count = len(results)
        router_logger.info(f"videos.py: After ES fallback, results len: {len(results)}")

    brave_res = []
    try:
        router_logger.info("videos.py: Awaiting brave_task")
        brave_res = await brave_task
        router_logger.info(f"videos.py: brave_task finished with {len(brave_res)} items")
    except Exception as e:
        router_logger.error(f"videos.py: brave_task exception: {e}", exc_info=True)

    # Brave results come FIRST, with major video platforms (YouTube, Vimeo, etc.) prioritized at the top
    if brave_res:
        def is_major_video_platform(u: str) -> bool:
            u_lower = u.lower()
            return any(dom in u_lower for dom in ["youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "tiktok.com"])

        yt_brave = [item for item in brave_res if is_major_video_platform(item.get("url", ""))]
        other_brave = [item for item in brave_res if not is_major_video_platform(item.get("url", ""))]
        ordered_brave = yt_brave + other_brave

        seen_vid = {item["url"] for item in ordered_brave}
        brave_list = []
        for item in ordered_brave:
            try:
                v_url = item["url"]
                raw_thumb = item.get("thumbnail_url") or ""
                brave_list.append(VideoResult(
                    url=v_url,
                    title=item.get("title") or "Untitled Video",
                    thumbnail_url=get_high_res_thumbnail(v_url, raw_thumb),
                    page_url=item.get("page_url") or item.get("url"),
                    duration=item.get("duration") or None
                ))
            except Exception as e:
                router_logger.error(f"videos.py: Error appending VideoResult: {e}")
        db_extra = [r for r in results if r.url not in seen_vid]
        results = brave_list + db_extra
        total_count = max(total_count, len(results))
        router_logger.info(f"videos.py: Merged brave_res (YouTube prioritized), final results len: {len(results)}, total_count: {total_count}")


    took = (time.time() - start_time) * 1000
    router_logger.info(f"videos.py: Returning VideoSearchResponse with len: {len(results)}")
    
    try:
        response = VideoSearchResponse(query=q, results=results, total_results=total_count, took_ms=round(took, 2))
        return response
    except Exception as e:
        router_logger.error(f"videos.py: Error creating VideoSearchResponse: {e}", exc_info=True)
        raise e

