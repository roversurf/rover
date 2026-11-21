import time
import asyncio
from fastapi import APIRouter, Query
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from lib.constants import ADULT_DOMAINS
from api.routers.web import fetch_external_results, save_external_results_to_db

router = APIRouter()


@router.get("/roveric")
async def roveric(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    date_filter: Optional[str] = Query(None, description="anytime|day|week|month|year"),
    sort: Optional[str] = Query(None, description="relevance|newest"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    safe: bool = Query(True),
):
    """
    Rover Pure Search — Direct ElasticSearch only.
    No MetaSearch, no SpellCheck, no DB boost.
    CLI-speed results (~150-200ms).
    """
    start_time = time.time()
    
    from api.wiki import prewarm
    prewarm(q)
    
    offset = (page - 1) * size
    extra_filters = []
    
    if safe:
        extra_filters.append({
            "bool": {
                "must_not": [
                    {"terms": {"domain": ADULT_DOMAINS}},
                ]
            }
        })

    async def get_es():
        return await search_pages(
            query=q,
            offset=offset,
            size=size,
            date_filter=date_filter,
            sort_by=sort if sort and sort != "relevance" else None,
            extra_filters=extra_filters if extra_filters else None,
            region=region,
            language=language,
        )

    async def get_meta():
        # Sadece ilk sayfadaysak metasearch yap (sayfalama dış motorlarda genelde farklıdır)
        if page == 1:
            try:
                res = await fetch_external_results(q, region, language)
                if res:
                    asyncio.create_task(save_external_results_to_db(res, q, "metasearch"))
                return res
            except Exception:
                pass
        return []

    # İkisini aynı anda bekliyoruz (Parallel Execution)
    es_result, meta_result = await asyncio.gather(get_es(), get_meta())

    hits = []
    seen_urls = set()

    # 1. Önce MetaSearch sonuçlarını ekle (En üstte çıksın)
    for r in meta_result:
        url = r.get("url", "")
        if url and url not in seen_urls:
            hits.append({
                "title": r.get("title") or "No Title",
                "url": url,
                "snippet": r.get("snippet", ""),
                "score": 100.0, # MetaSearch sonuçlarına yüksek skor veriyoruz ki üstte kalsın
                "domain": r.get("source", ""),
                "favicon_url": ""
            })
            seen_urls.add(url)

    # 2. Sonra ElasticSearch sonuçlarını ekle
    for hit in es_result.get("hits", []):
        url = hit.get("url", "")
        if url and url not in seen_urls:
            hits.append({
                "title": hit.get("title") or "No Title",
                "url": url,
                "snippet": (hit.get("snippet") or "")[:300],
                "score": hit.get("score", 0.0),
                "domain": hit.get("domain", ""),
                "favicon_url": ensure_favicon(hit),
            })
            seen_urls.add(url)

    took_ms = round((time.time() - start_time) * 1000, 2)
    total = es_result.get("total", 0) + len(meta_result)

    return {
        "query": q,
        "results": hits,
        "total_results": total,
        "took_ms": took_ms,
        "engine": "rover-hybrid",
    }
