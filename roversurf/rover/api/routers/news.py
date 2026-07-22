import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from api.models import NewsSearchResponse, NewsResult
from lib.constants import ADULT_DOMAINS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio

router = APIRouter()

# Expanded news domains — much broader coverage
NEWS_DOMAINS = [
    # International
    "bbc.com", "bbc.co.uk", "cnn.com", "reuters.com", "nytimes.com", "theguardian.com",
    "aljazeera.com", "washingtonpost.com", "apnews.com", "nbcnews.com",
    "foxnews.com", "abcnews.go.com", "bloomberg.com", "cnbc.com",
    "news.yahoo.com", "huffpost.com", "politico.com", "thehill.com",
    "vox.com", "vice.com", "axios.com", "npr.org", "pbs.org",
    "usatoday.com", "nypost.com", "latimes.com", "chicagotribune.com",
    "forbes.com", "fortune.com", "businessinsider.com", "insider.com",
    "independent.co.uk", "telegraph.co.uk", "mirror.co.uk", "dailymail.co.uk",
    "sky.com", "itv.com", "channel4.com", "euronews.com",
    # German
    "bild.de", "spiegel.de", "zeit.de", "welt.de", "faz.net", "tagesschau.de", "stern.de",
    "sueddeutsche.de", "handelsblatt.com", "n-tv.de", "focus.de",
    # French
    "lemonde.fr", "lefigaro.fr", "liberation.fr", "france24.com", "rfi.fr", "leparisien.fr",
    # Spanish
    "elpais.com", "elmundo.es", "lavanguardia.com", "abc.es",
    # Italian
    "corriere.it", "repubblica.it", "lastampa.it", "ansa.it",
    # Turkish
    "hurriyet.com.tr", "ntv.com.tr", "haberturk.com", "sabah.com.tr",
    "milliyet.com.tr", "sozcu.com.tr", "cnnturk.com", "trthaber.com",
    "aa.com.tr", "ensonhaber.com", "yenisafak.com", "t24.com.tr",
    "bbc.com/turkce", "dw.com/tr", "cumhuriyet.com.tr", "birgun.net",
    # Russian
    "rt.com", "tass.com",
    # Tech news
    "techcrunch.com", "theverge.com", "wired.com", "arstechnica.com",
    "engadget.com", "gizmodo.com", "mashable.com", "zdnet.com",
    "cnet.com", "tomshardware.com", "anandtech.com",
    # Science
    "nature.com", "sciencedaily.com", "newscientist.com", "livescience.com",
    # Sports
    "espn.com", "bbc.com/sport", "skysports.com", "bleacherreport.com",
    # Crypto/Finance
    "coindesk.com", "cointelegraph.com", "marketwatch.com", "ft.com",
    # Asian
    "scmp.com", "japantimes.co.jp", "koreaherald.com", "straitstimes.com",
    # Middle East
    "haaretz.com", "timesofisrael.com", "arabnews.com",
    # India
    "timesofindia.indiatimes.com", "ndtv.com", "thehindu.com", "hindustantimes.com",
    # Australia
    "abc.net.au", "smh.com.au", "news.com.au",
    # Canada
    "cbc.ca", "globalnews.ca", "thestar.com",
    # Brazil
    "globo.com", "folha.uol.com.br",
]


@router.get("/search/news", response_model=NewsSearchResponse)
async def search_news(
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None),
    sort: Optional[str] = Query(None, description="relevance|newest"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    safe_search: bool = Query(True),
):
    cache_key = build_key("news", {"q": q, "page": page, "date": date_filter, "sort": sort, "region": region, "lang": language, "safe": safe_search})

    cached = await get_cached(cache_key)
    if cached is not None:
        if not should_refresh(cache_key):
            return NewsSearchResponse(**cached)
        if should_refresh(cache_key) and cache_key not in _pending_refresh:
            mark_refreshing(cache_key)
            async def _bg():
                try:
                    result = await _execute_news_search(q, page, date_filter, sort, region, language, safe_search)
                    await set_cached(cache_key, result.model_dump())
                except Exception:
                    pass
                finally:
                    mark_refreshed(cache_key)
            asyncio.create_task(_bg())
            return NewsSearchResponse(**cached)

    result = await _execute_news_search(q, page, date_filter, sort, region, language, safe_search)
    await set_cached(cache_key, result.model_dump())
    return result


async def _execute_news_search(q, page, date_filter, sort, region, language, safe_search):
    start_time = time.time()

    offset = (page - 1) * 20

    extra_filters = [{"terms": {"domain": NEWS_DOMAINS}}]
    
    if safe_search:
        extra_filters.append({
            "bool": {
                "must_not": [
                    {"terms": {"domain": ADULT_DOMAINS}},
                ]
            }
        })

    effective_sort = sort if sort and sort != "relevance" else "newest"

    result = await search_pages(
        query=q,
        offset=offset,
        size=20,
        date_filter=date_filter,
        extra_filters=extra_filters,
        sort_by=effective_sort,
        region=region,
        language=language,
    )

    results = []
    for hit in result["hits"]:
        crawled = hit.get("crawled_at", "")
        date_str = crawled[:10] if crawled else "Recent"
        source = hit.get("domain", "Web")

        results.append(NewsResult(
            title=hit["title"] or "News Update",
            url=hit["url"],
            snippet=hit["snippet"] or "No summary available.",
            date=date_str,
            source=source,
            favicon_url=ensure_favicon(hit),
        ))

    took = (time.time() - start_time) * 1000
    return NewsSearchResponse(query=q, results=results, total_results=result["total"], took_ms=round(took, 2))
