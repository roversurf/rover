import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from api.models import ShoppingResult, ShoppingSearchResponse
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio

router = APIRouter()

# Instead of hardcoding domains, shopping results are ANY page that has a price.
# We keep domain list only as a boost signal, not a hard filter.
SHOPPING_DOMAINS = [
    "amazon.com", "amazon.co.uk", "amazon.de", "amazon.fr", "amazon.com.tr",
    "ebay.com", "ebay.co.uk", "ebay.de",
    "etsy.com", "aliexpress.com", "temu.com",
    "walmart.com", "target.com", "bestbuy.com",
    "shopify.com", "hepsiburada.com", "trendyol.com", "n11.com",
    "mediamarkt.com.tr", "teknosa.com", "gittigidiyor.com",
    "newegg.com", "bhphotovideo.com", "costco.com",
    "ikea.com", "zara.com", "hm.com", "nike.com",
    "adidas.com", "apple.com", "samsung.com",
    "wayfair.com", "overstock.com", "macys.com",
    "nordstrom.com", "zappos.com", "asos.com",
    "shein.com", "wish.com", "banggood.com",
]


@router.get("/search/shopping", response_model=ShoppingSearchResponse)
async def search_shopping(
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    price: Optional[str] = Query(None, description="any|under25|25to50|50to100|100to200|over200"),
    condition: Optional[str] = Query(None, description="any|new|used|refurbished"),
    sort: Optional[str] = Query(None, description="relevance|price_low|price_high|newest"),
):
    cache_key = build_key("shop", {"q": q, "page": page, "price": price, "cond": condition, "sort": sort})

    cached = await get_cached(cache_key)
    if cached is not None:
        if not should_refresh(cache_key):
            return ShoppingSearchResponse(**cached)
        if should_refresh(cache_key) and cache_key not in _pending_refresh:
            mark_refreshing(cache_key)
            async def _bg():
                try:
                    result = await _execute_shopping_search(q, page, price, condition, sort)
                    await set_cached(cache_key, result.model_dump())
                except Exception:
                    pass
                finally:
                    mark_refreshed(cache_key)
            asyncio.create_task(_bg())
            return ShoppingSearchResponse(**cached)

    result = await _execute_shopping_search(q, page, price, condition, sort)
    await set_cached(cache_key, result.model_dump())
    return result


async def _execute_shopping_search(q, page, price, condition, sort):
    start_time = time.time()

    offset = (page - 1) * 20

    extra_filters = [
        {"exists": {"field": "price"}},
        {"range": {"price": {"gt": 0}}},
    ]

    if price and price != "any":
        if price == "under25":
            extra_filters.append({"range": {"price": {"lt": 25}}})
        elif price == "25to50":
            extra_filters.append({"range": {"price": {"gte": 25, "lte": 50}}})
        elif price == "50to100":
            extra_filters.append({"range": {"price": {"gte": 50, "lte": 100}}})
        elif price == "100to200":
            extra_filters.append({"range": {"price": {"gte": 100, "lte": 200}}})
        elif price == "over200":
            extra_filters.append({"range": {"price": {"gt": 200}}})

    search_query = q
    if condition and condition != "any":
        search_query = f"{q} {condition}"

    result = await search_pages(
        query=search_query,
        offset=offset,
        size=20,
        date_filter=None,
        extra_filters=extra_filters,
        sort_by=sort if sort and sort != "relevance" else None,
    )

    results = []
    for hit in result["hits"]:
        results.append(ShoppingResult(
            title=hit["title"] or "No Title",
            url=hit["url"],
            snippet=hit["snippet"] or "",
            score=hit["score"] or 0.0,
            domain=hit.get("domain", ""),
            price=hit.get("price"),
            favicon_url=ensure_favicon(hit),
        ))

    took = (time.time() - start_time) * 1000
    return ShoppingSearchResponse(
        query=q,
        results=results,
        total_results=result["total"],
        took_ms=round(took, 2),
    )
