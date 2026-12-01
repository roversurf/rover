"""
Brave Search API client (web, images, videos, news).

Every call reserves a unit from lib.quota first, so the monthly quota is
spread over the month and never runs out. Results from this API must NOT be
persisted (Brave's terms and the project rule): callers may show them in the
live response only.

The key comes from BRAVE_API_KEY in .env.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Dict, List

import httpx

from lib import quota

os.makedirs("logs", exist_ok=True)
logger = logging.getLogger("braveapi")
logger.setLevel(logging.INFO)
if not logger.handlers:
    fh = logging.FileHandler("logs/braveapi.log")
    fh.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(fh)

BASE = "https://api.search.brave.com/res/v1"
SOURCE = "braveapi"

_TAG_RE = re.compile(r"<[^>]+>")
_client: httpx.AsyncClient | None = None


def _clean(text: str) -> str:
    return _TAG_RE.sub("", text or "").strip()


def _get_client() -> httpx.AsyncClient:
    # One keep-alive client per process: no TLS handshake on each search.
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(2.5, connect=1.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=60),
            headers={"Accept": "application/json", "Accept-Encoding": "gzip"},
        )
    return _client


async def _call(endpoint: str, params: dict, purpose: str) -> dict | None:
    """Reserve quota, call the API, handle quota errors. None = no data."""
    if not await quota.try_acquire("brave", purpose):
        return None
    try:
        resp = await _get_client().get(
            f"{BASE}/{endpoint}", params=params,
            headers={"X-Subscription-Token": quota.api_key("brave")},
        )
    except Exception as e:
        logger.warning(f"{endpoint} request failed: {e}")
        return None
    if resp.status_code in (401, 402, 403, 429):
        # 429 is per-second rate limiting on short bursts, the rest are account level.
        quota.pause("brave", 5 if resp.status_code == 429 and "per second" in resp.text.lower() else None)
        logger.error(f"{endpoint} status={resp.status_code} body={resp.text[:200]}")
        return None
    if resp.status_code != 200:
        logger.warning(f"{endpoint} status={resp.status_code}")
        return None
    return resp.json()


def _base_params(query: str, region: str, count: int, safe_search: bool, offset: int = 0) -> dict:
    params = {"q": query, "count": count, "safesearch": "strict" if safe_search else "off"}
    if offset:
        params["offset"] = offset
    if region and region.lower() not in ("global", "all", ""):
        params["country"] = region.upper()
    return params


async def brave_web(query: str, region: str = "global", page: int = 1, safe_search: bool = False) -> Dict:
    """Web results plus Brave's extra blocks (FAQ, discussions, infobox)."""
    params = _base_params(query, region, 20, safe_search, offset=max(0, page - 1))
    params["extra_snippets"] = "true"
    data = await _call("web/search", params, "web")
    if not data:
        return {"results": [], "faq": [], "discussions": []}
    results = []
    for item in data.get("web", {}).get("results", []):
        url, title = item.get("url", ""), _clean(item.get("title", ""))
        if url and title:
            snippet = _clean(item.get("description", ""))
            extra = [_clean(x) for x in item.get("extra_snippets", []) or []]
            if len(snippet) < 80 and extra:
                snippet = (snippet + " " + extra[0]).strip()
            thumb = item.get("thumbnail") or {}
            video = item.get("video") or {}
            results.append({
                "title": title, "url": url, "snippet": snippet[:400], "source": SOURCE,
                "date": item.get("page_age") or item.get("age") or None,
                # Picture next to the result (not when Brave says it is the site's logo).
                "thumbnail": None if thumb.get("logo") else (thumb.get("src") or None),
                "video": {"duration": video.get("duration"), "views": video.get("views"),
                          "creator": video.get("creator") or video.get("publisher")} if video else None,
            })
    faq = [
        {"question": _clean(f.get("question", "")), "answer": _clean(f.get("answer", "")),
         "url": f.get("url", ""), "title": _clean(f.get("title", ""))}
        for f in data.get("faq", {}).get("results", []) if f.get("question")
    ]
    discussions = [
        {"title": _clean(d.get("title", "")), "url": d.get("url", ""),
         "snippet": _clean(d.get("description", ""))[:300],
         "forum": (d.get("data") or {}).get("forum_name", "")}
        for d in data.get("discussions", {}).get("results", []) if d.get("url")
    ]
    altered = (data.get("query") or {}).get("altered")
    return {"results": results, "faq": faq, "discussions": discussions, "altered": altered}


async def brave_images(query: str, region: str = "global", safe_search: bool = False) -> List[Dict]:
    data = await _call("images/search", _base_params(query, region, 100, safe_search), "media")
    out = []
    for item in (data or {}).get("results", []):
        props, thumb = item.get("properties", {}) or {}, item.get("thumbnail", {}) or {}
        if props.get("url") and item.get("url"):
            out.append({
                "url": props["url"], "alt": _clean(item.get("title", "")),
                "page_url": item["url"], "page_title": _clean(item.get("title", "")),
                "thumbnail": thumb.get("src", ""),
                "width": props.get("width") or thumb.get("width"),
                "height": props.get("height") or thumb.get("height"),
                "source": SOURCE,
            })
    return out


async def brave_videos(query: str, region: str = "global", safe_search: bool = False) -> List[Dict]:
    data = await _call("videos/search", _base_params(query, region, 40, safe_search), "media")
    out = []
    for item in (data or {}).get("results", []):
        url, title = item.get("url", ""), _clean(item.get("title", ""))
        if url and title:
            out.append({
                "url": url, "title": title, "page_url": url,
                "thumbnail_url": (item.get("thumbnail") or {}).get("src", ""),
                "duration": (item.get("video") or {}).get("duration"),
                "source": SOURCE,
            })
    return out


async def brave_news(query: str, region: str = "global", safe_search: bool = False) -> List[Dict]:
    data = await _call("news/search", _base_params(query, region, 30, safe_search), "media")
    out = []
    for item in (data or {}).get("results", []):
        url, title = item.get("url", ""), _clean(item.get("title", ""))
        if not (url and title):
            continue
        page_age = item.get("page_age", "")
        source_name = (item.get("profile") or {}).get("name") or (item.get("meta_url") or {}).get("hostname", "Web")
        out.append({
            "title": title, "url": url, "snippet": _clean(item.get("description", ""))[:300],
            "date": page_age or item.get("age", ""),
            "source_name": source_name, "source": SOURCE,
            "thumbnail": (item.get("thumbnail") or {}).get("src", ""),
        })
    return out
