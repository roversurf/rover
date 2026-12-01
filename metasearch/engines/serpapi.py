"""
SerpAPI client (Google, Yandex, Bing, Google Images, Google News).

SerpAPI is slow (1-3 s) and has a tiny quota, so it is never awaited on the
search hot path. It runs in the background to upgrade cached results; the
next search for the same query shows the upgraded version.

Every engine call costs one credit, so callers pick engines carefully.
SerpAPI does not charge for an identical query repeated within an hour
(its own cache), which keeps retries free.

Keys come from SERPAPI_API_KEY (and SERPAPI_API_KEY_2 ... for more accounts) in .env.
"""
from __future__ import annotations

import logging
import os
import time

import httpx

from lib import quota

os.makedirs("logs", exist_ok=True)
logger = logging.getLogger("serpapi")
logger.setLevel(logging.INFO)
if not logger.handlers:
    fh = logging.FileHandler("logs/serpapi.log")
    fh.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(fh)

BASE = "https://serpapi.com"
_client: httpx.AsyncClient | None = None
_account_checked_at: dict[str, float] = {}
_RESERVE = int(os.getenv("SERPAPI_RESERVE", "15"))

YANDEX_DOMAINS = {"tr": "yandex.com.tr", "ru": "yandex.ru", "by": "yandex.by", "kz": "yandex.kz", "ua": "yandex.ua"}


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=3.0))
    return _client


async def _sync_account(account: str, key: str):
    """The account endpoint is free. Pause an account when its real balance is low."""
    if time.time() - _account_checked_at.get(account, 0) < 1800:
        return
    _account_checked_at[account] = time.time()
    try:
        r = await _get_client().get(f"{BASE}/account.json", params={"api_key": key}, timeout=5)
        if r.status_code == 200:
            left = r.json().get("total_searches_left", r.json().get("plan_searches_left"))
            if left is not None and int(left) <= _RESERVE:
                quota.pause(account, 6 * 3600)
                logger.warning(f"{account}: {left} searches left, pausing")
    except Exception as e:
        logger.warning(f"{account}: account check failed: {e}")


async def _call(params: dict, purpose: str, timeout: float = 20.0) -> dict | None:
    """One SerpAPI search on the first account that still has budget today
    (SERPAPI_API_KEY, then SERPAPI_API_KEY_2 ...). An account the API refuses is
    paused and the next one is tried."""
    tried: tuple[str, ...] = ()
    while quota.available("serpapi"):
        got = await quota.acquire_key("serpapi", purpose, skip=tried)
        if not got:
            return None
        account, key = got
        tried += (account,)
        await _sync_account(account, key)
        try:
            r = await _get_client().get(f"{BASE}/search.json", params={**params, "api_key": key, "output": "json"},
                                        timeout=timeout)
        except Exception as e:
            logger.warning(f"{params.get('engine')} request failed: {type(e).__name__} {e}")
            return None
        if r.status_code in (401, 402, 403, 429):
            quota.pause(account)
            logger.error(f"{account}: status={r.status_code} body={r.text[:200]}")
            continue
        if r.status_code != 200:
            logger.warning(f"{params.get('engine')} status={r.status_code}")
            return None
        data = r.json()
        if data.get("error"):
            if "run out" in data["error"].lower() or "limit" in data["error"].lower():
                quota.pause(account)
                logger.info(f"{account}: {data['error']}")
                continue
            # "hasn't returned any results" is a normal empty answer
            logger.info(f"{params.get('engine')} error: {data['error']}")
            return None
        logger.info(f"{params.get('engine')} ok ({account}) q={params.get('q') or params.get('text')!r}")
        return data
    return None


def _organic(items: list, source: str) -> list[dict]:
    out = []
    for it in items or []:
        url, title = it.get("link", ""), (it.get("title") or "").strip()
        if url and title:
            out.append({
                "title": title, "url": url, "snippet": (it.get("snippet") or "")[:400],
                "source": source, "date": it.get("date"),
            })
    return out


async def bing_web(query: str, region: str = "global", count: int = 50, purpose: str = "enrich") -> dict | None:
    """Bing through SerpAPI: up to 50 results for one credit (Google gives 10)."""
    params = {"engine": "bing", "q": query, "count": count}
    if region and region not in ("global", "all"):
        params["cc"] = region.upper()
    data = await _call(params, purpose)
    if not data:
        return None
    return {
        "results": _organic(data.get("organic_results"), "bing_serp"),
        "related_searches": [r.get("query") for r in data.get("related_searches") or [] if r.get("query")],
    }


async def google_web(query: str, region: str = "global", language: str | None = None, page: int = 1,
                     purpose: str = "enrich") -> dict | None:
    params = {"engine": "google", "q": query, "start": (page - 1) * 10}
    if region and region not in ("global", "all"):
        params["gl"] = region.lower()
    if language and language not in ("all", "any"):
        params["hl"] = language.lower()
    data = await _call(params, purpose)
    if not data:
        return None
    kg = data.get("knowledge_graph") or {}
    ab = data.get("answer_box") or {}
    return {
        "results": _organic(data.get("organic_results"), "google"),
        "people_also_ask": [
            {"question": q.get("question", ""), "answer": q.get("snippet") or " ".join(q.get("list") or []),
             "url": q.get("link", ""), "title": q.get("title", "")}
            for q in data.get("related_questions") or [] if q.get("question")
        ],
        "related_searches": [r.get("query") for r in data.get("related_searches") or [] if r.get("query")],
        "knowledge_graph": {
            "title": kg.get("title"), "type": kg.get("type"), "description": kg.get("description"),
            "url": (kg.get("source") or {}).get("link") or kg.get("website"),
            "image": (kg.get("header_images") or [{}])[0].get("image") if kg.get("header_images") else kg.get("image"),
        } if kg.get("title") else None,
        "answer_box": {
            "type": ab.get("type"), "answer": ab.get("answer") or ab.get("result"),
            "snippet": ab.get("snippet"), "title": ab.get("title"), "url": ab.get("link"),
        } if ab else None,
        "total": (data.get("search_information") or {}).get("total_results"),
    }


async def yandex_web(query: str, region: str = "global", page: int = 1) -> dict | None:
    params = {"engine": "yandex", "text": query, "p": page - 1,
              "yandex_domain": YANDEX_DOMAINS.get((region or "").lower(), "yandex.com")}
    data = await _call(params, "enrich")
    if not data:
        return None
    return {"results": _organic(data.get("organic_results"), "yandex")}


async def google_images(query: str, region: str = "global") -> list[dict]:
    params = {"engine": "google_images", "q": query}
    if region and region not in ("global", "all"):
        params["gl"] = region.lower()
    data = await _call(params, "media")
    out = []
    for it in (data or {}).get("images_results", []):
        if it.get("original") and it.get("link"):
            out.append({
                "url": it["original"], "alt": it.get("title", ""), "page_url": it["link"],
                "page_title": it.get("title", ""), "thumbnail": it.get("thumbnail", ""),
                "width": it.get("original_width"), "height": it.get("original_height"),
                "source": "google",
            })
    return out


async def google_news(query: str, region: str = "global") -> list[dict]:
    params = {"engine": "google_news", "q": query}
    if region and region not in ("global", "all"):
        params["gl"] = region.lower()
    data = await _call(params, "media")
    out = []
    for it in (data or {}).get("news_results", []):
        stories = it.get("stories") or [it]
        for s in stories:
            if s.get("link") and s.get("title"):
                out.append({
                    "title": s["title"], "url": s["link"], "snippet": s.get("snippet", "") or "",
                    "date": s.get("iso_date") or s.get("date") or "",
                    "source_name": (s.get("source") or {}).get("name", ""),
                    "thumbnail": s.get("thumbnail", ""), "source": "google",
                })
    return out


async def google_shopping(query: str, region: str = "global", language: str | None = None) -> list[dict]:
    """Products with price, store, picture and rating (Google Shopping)."""
    params = {"engine": "google_shopping", "q": query}
    if region and region not in ("global", "all"):
        params["gl"] = region.lower()
    if language and language not in ("all", "any"):
        params["hl"] = language.lower()
    data = await _call(params, "shopping")
    out = []
    for it in (data or {}).get("shopping_results", []):
        link = it.get("product_link") or it.get("link")
        if not (link and it.get("title")):
            continue
        out.append({
            "title": it["title"], "url": link, "store": it.get("source") or "",
            "price": it.get("extracted_price"), "price_text": it.get("price") or "",
            "old_price_text": it.get("old_price") or "", "image": it.get("thumbnail") or "",
            "rating": it.get("rating"), "reviews": it.get("reviews"), "delivery": it.get("delivery") or "",
            "source": "google",
        })
    return out


async def google_videos(query: str, region: str = "global") -> list[dict]:
    params = {"engine": "google_videos", "q": query}
    if region and region not in ("global", "all"):
        params["gl"] = region.lower()
    data = await _call(params, "media")
    out = []
    for it in (data or {}).get("video_results", []):
        if it.get("link") and it.get("title"):
            out.append({"url": it["link"], "title": it["title"], "page_url": it["link"],
                        "thumbnail_url": (it.get("thumbnail") or ""), "duration": it.get("duration"),
                        "publisher": it.get("channel") or it.get("displayed_link"), "date": it.get("date"),
                        "source": "google"})
    return out


async def google_events(query: str, region: str = "tr", language: str = "tr") -> list[dict]:
    """Upcoming events for an artist (Google Events): date, venue, city, ticket sellers."""
    data = await _call({"engine": "google_events", "q": query, "gl": region, "hl": language}, "events", timeout=50)
    out = []
    for e in (data or {}).get("events_results", [])[:12]:
        date = e.get("date") or {}
        addr = e.get("address") or []
        out.append({
            "title": e.get("title"), "start": date.get("start_date"), "when": date.get("when"),
            "venue": (e.get("venue") or {}).get("name") or (addr[0] if addr else None),
            "city": addr[-1] if len(addr) > 1 else None, "link": e.get("link"),
            "tickets": [{"source": t.get("source"), "link": t.get("link")} for t in e.get("ticket_info") or []
                        if t.get("link") and t.get("link_type") == "tickets"][:2],
        })
    return out


async def artist_events(name: str, region: str = "tr", language: str = "tr") -> list[dict] | None:
    """A musician's upcoming events as Google lists them on its results page (Bubilet,
    Biletix, Bandsintown ...). The separate Google Events engine does not find artists
    outside the US, the normal results page does. One credit, asked every few days."""
    data = await _call({"engine": "google", "q": name, "gl": region, "hl": language}, "events", timeout=40)
    if data is None:
        return None  # not asked (budget) or failed: unknown, not "no events"
    out = []
    for e in (data or {}).get("events_results", [])[:12]:
        date = e.get("date") or {}
        link = e.get("link")
        out.append({"title": e.get("title"), "start": date.get("start_date"), "when": date.get("when"),
                    "venue": e.get("venue") or (e.get("address") or [None])[0], "city": e.get("title"), "link": link,
                    "tickets": [{"source": e.get("source"), "link": link}] if e.get("source") and link else []})
    return out
