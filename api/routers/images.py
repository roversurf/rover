import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import search_pages
from api.models import ImageSearchResponse, ImageResult
from lib.constants import ADULT_KEYWORDS, ADULT_DOMAINS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio
import logging
import os

import logging
import os

try:
    from metasearch.engines.braveapi import brave_image_search
except ImportError as e:
    brave_image_search = None
    os.makedirs("logs", exist_ok=True)
    with open("logs/braveapi.log", "a") as f:
        f.write(f"ImportError in images.py: {e}\n")

os.makedirs("logs", exist_ok=True)
router_logger = logging.getLogger("images_router")
router_logger.setLevel(logging.DEBUG)
if not router_logger.handlers:
    fh = logging.FileHandler("logs/braveapi.log")
    fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    router_logger.addHandler(fh)

router = APIRouter()

# Size filter thresholds
SIZE_FILTERS = {
    "large":  "(i.width > 1200 OR i.height > 1200)",
    "medium": "((i.width BETWEEN 400 AND 1200) OR (i.height BETWEEN 400 AND 1200))",
    "small":  "((i.width BETWEEN 50 AND 399) OR (i.height BETWEEN 50 AND 399))",
    "icon":   "(i.width < 100 AND i.height < 100 AND i.width > 0)",
}

# Blacklisted URL patterns (trackers, spacers, logos, etc.)
IMAGE_URL_BLACKLIST = [
    "spacer", "pixel", "blank", "tracking", "beacon",
    "1x1", "transparent.gif", "transparent.png",
    "sprite", "favicon",
    "widget", "loading", "spinner",
    "data:image",
]


# Date filter mapping
DATE_FILTERS = {
    "day": "NOW() - INTERVAL '1 day'",
    "week": "NOW() - INTERVAL '7 days'",
    "month": "NOW() - INTERVAL '30 days'",
    "year": "NOW() - INTERVAL '365 days'",
}


@router.get("/search/images", response_model=ImageSearchResponse)
async def search_images(
    q: str = Query(..., min_length=1, max_length=500),
    page: int = Query(1, ge=1, le=20),
    date_filter: Optional[str] = Query(None),
    size: Optional[str] = Query(None, description="any|large|medium|small|icon"),
    color: Optional[str] = Query(None, description="any|color|transparent"),
    image_type: Optional[str] = Query(None, description="any|photo|gif|clipart|icon"),
    safe_search: bool = Query(False, description="Filter explicit content"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    active: int = Query(0, description="1 when the user is looking at the Images tab"),
):
    from lib import media_search

    async def rover():
        r = await _execute_image_search(q, 1, date_filter, size, color, image_type, safe_search, region, language)
        return [{**x.model_dump(), "source": "rover"} for x in r.results]

    out = await media_search.search("img", q.strip(), region, safe_search, page, bool(active), rover)
    items = _filter_images(out["results"], size, image_type)
    results = [ImageResult(
        url=i["url"], alt=i.get("alt") or "", page_url=i.get("page_url") or "",
        page_title=i.get("page_title") or "", is_adult=bool(i.get("is_adult")),
        thumbnail_url=i.get("thumbnail") or i.get("thumbnail_url") or None, source=i.get("source"),
        width=i.get("width"), height=i.get("height"),
    ) for i in items]
    return ImageSearchResponse(query=q, results=results, total_results=out["total"], took_ms=out["took_ms"])


def _filter_images(items: list, size: Optional[str], image_type: Optional[str]) -> list:
    def ok(i):
        w, h = i.get("width") or 0, i.get("height") or 0
        if size and size != "any" and w and h:
            m = max(w, h)
            if size == "large" and m <= 1200: return False
            if size == "medium" and not (400 <= m <= 1200): return False
            if size == "small" and m >= 400: return False
            if size == "icon" and m >= 100: return False
        if image_type and image_type != "any":
            u = i.get("url", "").lower().split("?")[0]
            if image_type == "gif" and not u.endswith(".gif"): return False
            if image_type == "clipart" and not u.endswith((".png", ".svg")): return False
        return True
    return [i for i in items if ok(i)]


async def _execute_image_search(q, page, date_filter, size, color, image_type, safe_search, region, language):
    router_logger.info(f"[EXECUTE_IMAGE_SEARCH START] q='{q}', safe_search={safe_search}")
    start_time = time.time()
    offset = (page - 1) * 50

    async def fetch_brave():
        if brave_image_search:
            try:
                router_logger.info(f"[IMAGES BRAVE] Calling brave_image_search(query='{q}', safe_search={safe_search})")
                res = await asyncio.to_thread(brave_image_search, query=q, region=region or "global", count=50, safe_search=safe_search, debug=True)
                router_logger.info(f"[IMAGES BRAVE SUCCESS] Received {len(res)} items from Brave API")
                return res
            except Exception as e:
                router_logger.error(f"[IMAGES BRAVE ERROR] {e}", exc_info=True)
        else:
            router_logger.error("[IMAGES BRAVE] brave_image_search is None (ImportError)")
        return []
        
    brave_task = asyncio.create_task(fetch_brave())

    es_result = {"hits": [], "total": 0}

    async def _fetch_es():
        try:
            router_logger.info("[IMAGES ES] Starting search_pages in ES")
            r = await asyncio.wait_for(
                search_pages(query=q, offset=0, size=150, date_filter=date_filter, region=region, language=language),
                timeout=1.0
            )
            router_logger.info(f"[IMAGES ES SUCCESS] Returned {len(r.get('hits', []))} hits")
            return r
        except asyncio.TimeoutError:
            router_logger.error("[IMAGES ES TIMEOUT] Query timed out (>1.0s)")
        except Exception as e:
            router_logger.error(f"[IMAGES ES ERROR] {e}", exc_info=True)
        return {"hits": [], "total": 0}

    es_task = asyncio.create_task(_fetch_es())

    results = []
    total_count = 0

    try:
        ilike_pattern = f"%{q}%"
        where_clauses = [
            "NOT (i.width IS NOT NULL AND i.width < 10 AND i.height IS NOT NULL AND i.height < 10)",
            "i.format != 'ico'",
            "i.url LIKE 'http%'",
            "LENGTH(i.url) > 20",
        ]
        params = []
        param_idx = 1

        where_clauses.append("(i.alt ILIKE $1 OR p.title ILIKE $1 OR p.url ILIKE $1)")
        params.append(ilike_pattern)
        param_idx = 2

        if size and size != "any" and size in SIZE_FILTERS:
            where_clauses.append(SIZE_FILTERS[size])

        if color and color != "any":
            if color == "transparent":
                where_clauses.append("i.has_transparency = true")
            elif color == "grayscale":
                where_clauses.append("i.is_grayscale = true")
            elif color == "color":
                where_clauses.append("i.is_grayscale = false")

        if image_type and image_type != "any":
            if image_type == "photo":
                where_clauses.append("i.format IN ('jpg', 'jpeg')")
            elif image_type == "gif":
                where_clauses.append("i.format = 'gif'")
            elif image_type == "clipart":
                where_clauses.append("i.format IN ('svg', 'png')")
            elif image_type == "icon":
                where_clauses.append("(i.format = 'ico' OR (i.width < 100 AND i.height < 100 AND i.width > 0))")

        if date_filter and date_filter != "anytime" and date_filter in DATE_FILTERS:
            where_clauses.append(f"p.crawled_at >= {DATE_FILTERS[date_filter]}")

        blacklist_sql = ", ".join([f"'%{bl}%'" for bl in IMAGE_URL_BLACKLIST])
        where_str = " AND ".join(where_clauses) + f" AND i.url NOT ILIKE ANY(ARRAY[{blacklist_sql}])"

        async def _db_fetch():
            async with get_db_connection() as conn:
                await conn.execute("SET statement_timeout = 800;")
                query_sql = f"""
                    SELECT i.url, i.alt, i.width, i.height, i.format,
                           p.url as page_url, p.title as page_title
                    FROM images i
                    JOIN pages p ON i.page_id = p.id
                    WHERE {where_str}
                    ORDER BY 
                        CASE WHEN i.width >= 1000 AND i.height >= 1000 THEN 3
                             WHEN i.width >= 480 AND i.height >= 480 THEN 2
                             WHEN i.width IS NULL OR i.width < 300 THEN 0
                             ELSE 1 END DESC,
                        COALESCE(i.width * i.height, 0) DESC
                    LIMIT 50 OFFSET ${param_idx}
                """
                params.append(offset)
                r = await conn.fetch(query_sql, *params)
                return r, len(r)

        db_task = asyncio.create_task(_db_fetch())
        await asyncio.gather(es_task, db_task, return_exceptions=True)
        if not es_task.cancelled() and not es_task.exception():
            es_result = es_task.result() or {"hits": [], "total": 0}
        rows = []
        try:
            rows, total_count = db_task.result()
            router_logger.info(f"[IMAGES DB SUCCESS] Returned {len(rows)} rows")
        except Exception as e:
            router_logger.error(f"[IMAGES DB ERROR] {e}", exc_info=True)

        skipped_adult_count = 0
        for row in rows:
            url_str = row['url'].lower()
            alt_str = (row['alt'] or "").lower()
            p_url_str = row['page_url'].lower()
            p_title_str = (row['page_title'] or "").lower()
            
            is_adult = False
            import re
            text_regex = re.compile(r'\b(?:' + '|'.join(map(re.escape, ADULT_KEYWORDS)) + r')\b')
            if text_regex.search(alt_str) or text_regex.search(p_title_str):
                is_adult = True
            
            strict_url_kws = ["porn", "pornhub", "xnxx", "xvideos", "xhamster", "onlyfans", "hentai", "rule34", "brazzers", "youporn", "redtube", "chaturbate", "spankbang", "eporner", "tube8", "camgirl"]
            if not is_adult:
                for kw in strict_url_kws:
                    if kw in url_str or kw in p_url_str:
                        is_adult = True
                        break

            if not is_adult:
                for dom in ADULT_DOMAINS:
                    if dom in url_str or dom in p_url_str:
                        is_adult = True
                        break

            if safe_search and is_adult:
                skipped_adult_count += 1
                continue

            results.append(ImageResult(
                url=row['url'],
                alt=row['alt'] or "",
                page_url=row['page_url'],
                page_title=row['page_title'] or "",
                is_adult=is_adult,
                source="db"
            ))
        router_logger.info(f"[IMAGES DB FILTER] Processed DB rows -> valid: {len(results)}, skipped_adult: {skipped_adult_count}")
    except Exception as e:
        router_logger.error(f"[IMAGES DB LOOP ERROR] {e}", exc_info=True)

    if not results and es_result and "hits" in es_result:
        router_logger.info(f"[IMAGES ES FALLBACK] DB 0 results, evaluating {len(es_result['hits'])} ES hits")
        for hit in es_result["hits"]:
            img_url = hit.get("image") or hit.get("og_image") or hit.get("thumbnail")
            if img_url and str(img_url).startswith("http"):
                results.append(ImageResult(
                    url=str(img_url),
                    alt=hit.get("title") or q,
                    page_url=hit.get("url", ""),
                    page_title=hit.get("title") or "",
                    is_adult=False,
                    source="es"
                ))
        if results:
            total_count = len(results)
        router_logger.info(f"[IMAGES ES FALLBACK DONE] Results after ES fallback: {len(results)}")

    brave_res = []
    try:
        router_logger.info("[IMAGES BRAVE AWAIT] Awaiting brave_task")
        brave_res = await brave_task
        router_logger.info(f"[IMAGES BRAVE FINISHED] brave_task yielded {len(brave_res)} items")
    except Exception as e:
        router_logger.error(f"[IMAGES BRAVE TASK EXCEPTION] {e}", exc_info=True)

    if brave_res:
        seen_img = {item["url"] for item in brave_res}
        brave_list = []
        for item in brave_res:
            try:
                brave_list.append(ImageResult(
                    url=item["url"],
                    alt=item.get("alt") or "",
                    page_url=item.get("page_url") or "",
                    page_title=item.get("page_title") or "",
                    is_adult=False,
                    thumbnail_url=item.get("thumbnail") or None,
                    source="braveapi"
                ))
            except Exception as e:
                router_logger.error(f"[IMAGES ITEM APPEND ERROR] {e}")
        db_extra = [r for r in results if r.url not in seen_img]
        results = brave_list + db_extra
        total_count = max(total_count, len(results))
        router_logger.info(f"[IMAGES FINAL MERGE] Brave={len(brave_list)}, DB={len(db_extra)}, Total={len(results)}")

    took = (time.time() - start_time) * 1000
    router_logger.info(f"[IMAGES RESPONSE READY] Query='{q}', total_items={len(results)}, took_ms={took:.2f}")
    
    try:
        response = ImageSearchResponse(
            query=q,
            results=results,
            total_results=total_count,
            took_ms=round(took, 2)
        )
        return response
    except Exception as e:
        router_logger.error(f"[IMAGES RESPONSE MODEL ERROR] {e}", exc_info=True)
        raise e

