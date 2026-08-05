import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import search_pages
from api.models import ImageSearchResponse, ImageResult
from lib.constants import ADULT_KEYWORDS, ADULT_DOMAINS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio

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
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None),
    size: Optional[str] = Query(None, description="any|large|medium|small|icon"),
    color: Optional[str] = Query(None, description="any|color|transparent"),
    image_type: Optional[str] = Query(None, description="any|photo|gif|clipart|icon"),
    safe_search: bool = Query(True, description="Filter explicit content"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
):
    cache_key = build_key("img", {"q": q, "page": page, "date": date_filter, "size": size, "color": color, "type": image_type, "safe": safe_search, "region": region, "lang": language})

    cached = await get_cached(cache_key)
    if cached is not None:
        if not should_refresh(cache_key):
            return ImageSearchResponse(**cached)
        if should_refresh(cache_key) and cache_key not in _pending_refresh:
            mark_refreshing(cache_key)
            async def _bg():
                try:
                    result = await _execute_image_search(q, page, date_filter, size, color, image_type, safe_search, region, language)
                    await set_cached(cache_key, result.model_dump())
                except Exception:
                    pass
                finally:
                    mark_refreshed(cache_key)
            asyncio.create_task(_bg())
            return ImageSearchResponse(**cached)

    result = await _execute_image_search(q, page, date_filter, size, color, image_type, safe_search, region, language)
    await set_cached(cache_key, result.model_dump())
    return result


async def _execute_image_search(q, page, date_filter, size, color, image_type, safe_search, region, language):
    start_time = time.time()

    offset = (page - 1) * 50

    es_result = await search_pages(query=q, offset=0, size=150, date_filter=date_filter, region=region, language=language)
    page_ids = [hit["page_id"] for hit in es_result["hits"]]

    if not page_ids:
        took = (time.time() - start_time) * 1000
        return ImageSearchResponse(query=q, results=[], total_results=0, took_ms=round(took, 2))

    ilike_pattern = f"%{q}%"
    where_clauses = [
        "(i.page_id = ANY($1::int[]) OR i.alt ILIKE $2)",
        "NOT (i.width IS NOT NULL AND i.width < 10 AND i.height IS NOT NULL AND i.height < 10)",
        "i.format != 'ico'",
        "i.url LIKE 'http%'",
        "LENGTH(i.url) > 20",
    ]
    params: list = [page_ids, ilike_pattern]
    param_idx = 3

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

    results = []
    async with get_db_connection() as conn:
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
        rows = await conn.fetch(query_sql, *params)

        count_sql = f"SELECT COUNT(*) FROM images i JOIN pages p ON i.page_id = p.id WHERE {where_str}"
        total_count = await conn.fetchval(count_sql, *params[:-1]) or 0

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
                continue

            results.append(ImageResult(
                url=row['url'],
                alt=row['alt'] or "",
                page_url=row['page_url'],
                page_title=row['page_title'] or "",
                is_adult=is_adult
            ))

    took = (time.time() - start_time) * 1000
    return ImageSearchResponse(
        query=q,
        results=results,
        total_results=total_count,
        took_ms=round(took, 2)
    )
