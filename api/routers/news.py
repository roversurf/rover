import time
from fastapi import APIRouter, Query, BackgroundTasks
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from api.models import NewsSearchResponse, NewsResult
from lib.constants import ADULT_DOMAINS
from lib.search_cache import build_key, get_cached, set_cached, should_refresh, mark_refreshing, mark_refreshed, _pending_refresh
import asyncio
import logging
import os

try:
    from metasearch.engines.braveapi import brave_news_search
except ImportError as e:
    brave_news_search = None
    os.makedirs("logs", exist_ok=True)
    with open("logs/braveapi.log", "a") as f:
        f.write(f"ImportError in news.py: {e}\n")

os.makedirs("logs", exist_ok=True)
router_logger = logging.getLogger("news_router")
router_logger.setLevel(logging.DEBUG)
if not router_logger.handlers:
    fh = logging.FileHandler("logs/braveapi.log")
    fh.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    router_logger.addHandler(fh)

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
    q: str = Query(..., min_length=1, max_length=500),
    page: int = Query(1, ge=1, le=20),
    date_filter: Optional[str] = Query(None),
    sort: Optional[str] = Query(None, description="relevance|newest"),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    safe_search: bool = Query(False),
    active: int = Query(0, description="1 when the user is looking at the News tab"),
):
    from lib import media_search

    async def rover():
        r = await _execute_news_search(q, 1, date_filter, sort, region, language, safe_search)
        return [{"title": x.title, "url": x.url, "snippet": x.snippet, "date": x.date,
                 "source_name": x.source, "source": "rover"} for x in r.results]

    out = await media_search.search("news", q.strip(), region, safe_search, page, bool(active), rover)
    items = out["results"]
    if sort == "newest":
        items = sorted(items, key=lambda n: n.get("date") or "", reverse=True)
    results = [NewsResult(
        title=n.get("title") or "", url=n["url"], snippet=n.get("snippet") or "",
        date=n.get("date") or "", source=n.get("source_name") or "Web", thumbnail=n.get("thumbnail") or None,
    ) for n in items if n.get("url")]
    return NewsSearchResponse(query=q, results=results, total_results=out["total"], took_ms=out["took_ms"])


async def _execute_news_search(q, page, date_filter, sort, region, language, safe_search):
    router_logger.info(f"news.py: _execute_news_search started for query '{q}'")
    start_time = time.time()
    offset = (page - 1) * 20

    # Start Brave in parallel immediately
    async def fetch_brave():
        if brave_news_search:
            try:
                router_logger.info(f"news.py: Calling brave_news_search for '{q}'")
                res = await asyncio.to_thread(brave_news_search, query=q, region=region or "global", count=20, safe_search=safe_search, debug=True)
                router_logger.info(f"news.py: brave_news_search returned {len(res)} items")
                return res
            except Exception as e:
                router_logger.error(f"news.py: Brave API error: {e}", exc_info=True)
        else:
            router_logger.error("news.py: brave_news_search is None (ImportError)")
        return []

    brave_task = asyncio.create_task(fetch_brave())
    router_logger.info("news.py: brave_task created")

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

    es_result = {"hits": [], "total": 0}
    try:
        router_logger.info("news.py: Starting ES search_pages")
        es_result = await asyncio.wait_for(
            search_pages(
                query=q,
                offset=offset,
                size=20,
                date_filter=date_filter,
                extra_filters=extra_filters,
                sort_by=effective_sort,
                region=region,
                language=language,
            ),
            timeout=1.0
        )
        router_logger.info(f"news.py: ES returned {len(es_result.get('hits', []))} hits")
    except asyncio.TimeoutError:
        router_logger.error("news.py: ES query timed out (took > 1.0s)")
    except Exception as e:
        router_logger.error(f"news.py: ES error: {e}", exc_info=True)

    # Fallback: Search without strict NEWS_DOMAINS filter if 0 hits
    if not es_result.get("hits"):
        try:
            safe_filters = []
            if safe_search:
                safe_filters.append({"bool": {"must_not": [{"terms": {"domain": ADULT_DOMAINS}}]}})
            router_logger.info("news.py: Retrying ES without NEWS_DOMAINS filter")
            es_result = await asyncio.wait_for(
                search_pages(
                    query=q,
                    offset=offset,
                    size=20,
                    date_filter=date_filter,
                    extra_filters=safe_filters if safe_filters else None,
                    sort_by=effective_sort,
                    region=region,
                    language=language,
                ),
                timeout=1.0
            )
            router_logger.info(f"news.py: ES fallback returned {len(es_result.get('hits', []))} hits")
        except asyncio.TimeoutError:
            router_logger.error("news.py: ES fallback timed out")
        except Exception as e:
            router_logger.error(f"news.py: ES fallback error: {e}", exc_info=True)

    # Build ES results list
    es_results = []
    for hit in es_result.get("hits", []):
        crawled = hit.get("crawled_at", "")
        date_str = crawled[:10] if crawled else "Recent"
        source = hit.get("domain", "Web")
        es_results.append(NewsResult(
            title=hit.get("title") or "News Update",
            url=hit.get("url", ""),
            snippet=hit.get("snippet") or "No summary available.",
            date=date_str,
            source=source,
            favicon_url=ensure_favicon(hit),
        ))

    # Wait for Brave
    brave_res = []
    try:
        router_logger.info("news.py: Awaiting brave_task")
        brave_res = await brave_task
        router_logger.info(f"news.py: brave_task finished with {len(brave_res)} items")
    except Exception as e:
        router_logger.error(f"news.py: brave_task exception: {e}", exc_info=True)

    # Brave results come FIRST, then ES results after
    final_results = []
    seen_news = set()

    for item in brave_res:
        try:
            final_results.append(NewsResult(
                title=item.get("title") or "News Update",
                url=item["url"],
                snippet=item.get("snippet") or "No summary available.",
                date=item.get("date") or "Recent",
                source=item.get("source_name") or "Web",
                favicon_url="",
            ))
            seen_news.add(item["url"])
        except Exception as e:
            router_logger.error(f"news.py: Error appending Brave NewsResult: {e}")

    for r in es_results:
        if r.url not in seen_news:
            final_results.append(r)
            seen_news.add(r.url)

    total_count = max(es_result.get("total", 0), len(final_results))
    router_logger.info(f"news.py: Returning {len(final_results)} results, total_count={total_count}")

    took = (time.time() - start_time) * 1000
    return NewsSearchResponse(query=q, results=final_results, total_results=total_count, took_ms=round(took, 2))
