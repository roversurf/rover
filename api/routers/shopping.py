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
    q: str = Query(..., min_length=1, max_length=300),
    page: int = Query(1, ge=1, le=10),
    price: Optional[str] = Query(None, description="any|under25|25to50|50to100|100to200|over200"),
    condition: Optional[str] = Query(None, description="any|new|used|refurbished"),
    sort: Optional[str] = Query(None, description="relevance|price_low|price_high|newest"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
):
    """Products: Google Shopping (SerpAPI, cached 24 h so each query is paid once)
    plus pages with prices from Rover's own index."""
    import time as _t
    from lib import cache
    from metasearch.engines import serpapi
    t0 = _t.time()
    region = (region or "global").lower()
    key = cache.make_key("shop", q.strip(), region)
    entry = await cache.get("shop", key)
    if entry and entry["quality"] > 0 and entry["age"] < 24 * 3600:
        items = entry["data"]["results"]
    else:
        from lib import quota
        g_task = asyncio.ensure_future(serpapi.google_shopping(q.strip(), region, language))
        r_task = asyncio.ensure_future(_rover_products(q, condition, sort))
        await asyncio.wait({g_task, r_task}, timeout=quota.search_deadline(30.0))
        if not g_task.done() and not (r_task.done() and r_task.result()):
            await asyncio.wait({g_task}, timeout=30.0)  # nothing to show yet: never an empty page

        async def store():
            google = await g_task if not g_task.cancelled() else []
            rover = await r_task
            got = (google or []) + (rover or [])
            if got:
                await cache.put("shop", key, q.strip(), {"results": got}, quality=len(got))
            return got

        if g_task.done() and r_task.done():
            items = await store()
        else:  # Google is late: answer now, it lands in the cache for the next search
            items = r_task.result() if r_task.done() else []
            asyncio.create_task(store())
    items = _filter_products(items, price, sort)
    per = 20
    page_items = items[(page - 1) * per: page * per]
    from urllib.parse import urlparse
    results = [ShoppingResult(
        title=i.get("title", ""), url=i.get("url", ""), snippet=i.get("snippet", ""), score=float(i.get("score") or 0),
        domain=i.get("domain") or (urlparse(i.get("url", "")).hostname or "").removeprefix("www."),
        price=i.get("price"), price_text=i.get("price_text") or "", old_price_text=i.get("old_price_text") or "",
        image=i.get("image") or "", store=i.get("store") or "", rating=i.get("rating"), reviews=i.get("reviews"),
        delivery=i.get("delivery") or "",
    ) for i in page_items]
    return ShoppingSearchResponse(query=q, results=results, total_results=len(items), took_ms=round((_t.time() - t0) * 1000, 2))


_PRICE_RANGES = {"under25": (0, 25), "25to50": (25, 50), "50to100": (50, 100), "100to200": (100, 200), "over200": (200, 1e12)}


def _filter_products(items: list, price: Optional[str], sort: Optional[str]) -> list:
    if price in _PRICE_RANGES:
        lo, hi = _PRICE_RANGES[price]
        items = [i for i in items if i.get("price") is not None and lo <= i["price"] < hi]
    if sort == "price_low":
        items = sorted(items, key=lambda i: (i.get("price") is None, i.get("price") or 0))
    elif sort == "price_high":
        items = sorted(items, key=lambda i: -(i.get("price") or 0))
    return items


async def _rover_products(q, condition, sort) -> list:
    try:
        r = await asyncio.wait_for(_execute_shopping_search(q, 1, None, condition, sort), 1.5)
        return [{"title": x.title, "url": x.url, "snippet": x.snippet, "domain": x.domain, "price": x.price,
                 "price_text": f"{x.price:,.2f}" if x.price else "", "source": "rover"} for x in r.results]
    except Exception:
        return []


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

    result = {"hits": [], "total": 0}
    try:
        result = await search_pages(
            query=search_query,
            offset=offset,
            size=20,
            date_filter=None,
            extra_filters=extra_filters,
            sort_by=sort if sort and sort != "relevance" else None,
        )
    except Exception as e:
        print(f"[SHOPPING SEARCH] ES price search error: {e}")

    # Fallback: Search without strict price filter if 0 hits
    if not result.get("hits"):
        try:
            shop_boost_filter = [{"terms": {"domain": SHOPPING_DOMAINS}}]
            result = await search_pages(
                query=f"{search_query} buy price store",
                offset=offset,
                size=20,
                date_filter=None,
                extra_filters=None,
                sort_by=sort if sort and sort != "relevance" else None,
            )
        except Exception as e:
            print(f"[SHOPPING SEARCH] ES fallback search error: {e}")

    results = []
    for hit in result.get("hits", []):
        results.append(ShoppingResult(
            title=hit.get("title") or "No Title",
            url=hit.get("url", ""),
            snippet=hit.get("snippet") or "",
            score=hit.get("score") or 0.0,
            domain=hit.get("domain", ""),
            price=hit.get("price"),
            favicon_url=ensure_favicon(hit),
        ))

    took = (time.time() - start_time) * 1000
    return ShoppingSearchResponse(
        query=q,
        results=results,
        total_results=result.get("total", 0),
        took_ms=round(took, 2),
    )

