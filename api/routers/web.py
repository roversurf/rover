import time
from fastapi import APIRouter, Query
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from api.models import SearchResponse, SearchResult, SpellCheckResponse
from api.spellcheck import spell_checker
from api.wiki import prewarm
from lib.constants import ADULT_DOMAINS

router = APIRouter()



from fastapi import APIRouter, Query, Request
import asyncio

@router.get("/search", response_model=SearchResponse)
async def search(
    request: Request,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None, description="anytime|day|week|month|year"),
    sort: Optional[str] = Query(None, description="relevance|newest"),
    safe_search: bool = Query(True, description="Filter explicit content"),
    region: Optional[str] = Query(None, description="Country code (e.g., tr, us, global)"),
    language: Optional[str] = Query(None, description="Language code (e.g., tr, en)"),
    history_urls: Optional[str] = Query(None, description="Comma-separated URLs from local history"),
    r_src: Optional[str] = Query(None),
    r_ua: Optional[str] = Query(None),
    r_cli: Optional[str] = Query(None),
    r_sv: Optional[str] = Query(None),
    r_csrf: Optional[str] = Query(None),
    r_ei: Optional[str] = Query(None),
    r_sig: Optional[str] = Query(None),
    r_vid: Optional[str] = Query(None),
    r_oq: Optional[str] = Query(None),
    r_lp: Optional[str] = Query(None),
):
    start_time = time.time()

    from api.routers.utils import _log_api_analytics
    
    client_ip = request.client.host if request.client else "unknown"
    asyncio.create_task(_log_api_analytics(
        endpoint="/api/search",
        target_url=q,
        r_src=r_src,
        r_ua=r_ua,
        r_cli=r_cli,
        r_sv=r_sv,
        r_csrf=r_csrf,
        r_ei=r_ei,
        r_sig=r_sig,
        r_vid=r_vid,
        r_oq=r_oq,
        r_lp=r_lp,
        ip=client_ip
    ))

    prewarm(q)

    offset = (page - 1) * 20
    
    extra_filters = []
    if safe_search:
        # Block adult domains
        extra_filters.append({
            "bool": {
                "must_not": [
                    {"terms": {"domain": ADULT_DOMAINS}},
                ]
            }
        })

    boost_urls = []
    
    # 1. Personal History (Kişiselleştirilmiş Arama)
    if history_urls:
        boost_urls.extend([u.strip() for u in history_urls.split(",") if u.strip()])
        
    # 2. Collective Learning (Kolektif Öğrenme)
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as connection:
            rows = await connection.fetch('''
                SELECT url FROM click_logs
                WHERE query=$1
                GROUP BY url
                ORDER BY count(*) DESC
                LIMIT 5
            ''', q.lower().strip())
            for row in rows:
                boost_urls.append(row["url"])
    except Exception as e:
        print(f"[TRACK] Error fetching collective learning trends: {e}")

    result = await search_pages(
        query=q,
        offset=offset,
        size=20,
        date_filter=date_filter,
        sort_by=sort if sort and sort != "relevance" else None,
        extra_filters=extra_filters if extra_filters else None,
        region=region,
        language=language,
        boost_urls=list(set(boost_urls)) if boost_urls else None,
    )

    db_results = [
        SearchResult(
            title=hit["title"] or "No Title",
            url=hit["url"],
            snippet=hit["snippet"] or "",
            score=hit["score"] or 0.0,
            favicon_url=ensure_favicon(hit),
        )
        for hit in result["hits"]
    ]

    took = (time.time() - start_time) * 1000
    return SearchResponse(
        query=q,
        results=db_results,
        knowledge_panel=None,
        total_results=result["total"],
        took_ms=round(took, 2),
    )

@router.get("/search/spellcheck", response_model=SpellCheckResponse)
async def get_spellcheck(
    q: str = Query(..., min_length=1),
    r_lp: Optional[str] = Query("tr")
):
    print(f"[API] Spellcheck requested for q='{q}', lang='{r_lp}'", flush=True)
    correction = await spell_checker.check(q, r_lp or "tr")
    print(f"[API] Spellcheck result for q='{q}': correction='{correction}'", flush=True)
    return SpellCheckResponse(original_query=q, correction=correction)

