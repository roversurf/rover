"""
You.com Web Search API client (https://ydc-index.io/v1/search).

One call returns up to 100 web results, the most of any API we use, so it is
asked for 100 every time. The API has no image or video search; those tabs use
it through its web results:
  - images: the pictures (thumbnail_url) of the pages it finds,
  - videos: the same search limited to video sites (include_domains).

Key: YOUCOM_API_KEY in .env. Without it every function returns nothing.
Budget: lib/quota.py ("youcom", YOUCOM_MONTHLY_CAP).
"""
from __future__ import annotations

import logging
import os
import re
from urllib.parse import urlparse

import httpx

from lib import quota

os.makedirs("logs", exist_ok=True)
logger = logging.getLogger("youcom")
logger.setLevel(logging.INFO)
if not logger.handlers:
    fh = logging.FileHandler("logs/youcom.log")
    fh.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(fh)

URL = "https://ydc-index.io/v1/search"
# Countries the API accepts (anything else: no country filter).
COUNTRIES = {"AR", "AU", "AT", "BE", "BR", "CA", "CL", "DK", "FI", "FR", "DE", "HK", "IN", "ID", "IT", "JP", "KR",
             "MY", "MX", "NL", "NZ", "NO", "CN", "PL", "PT", "PH", "RU", "SA", "ZA", "ES", "SE", "CH", "TW", "TR",
             "GB", "US"}
VIDEO_SITES = ["youtube.com", "vimeo.com", "dailymotion.com", "twitch.tv", "tiktok.com", "ted.com"]

_client: httpx.AsyncClient | None = None


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=3.0))
    return _client


async def _search(query: str, region: str, purpose: str, safe: bool = False, count: int = 100,
                  include_domains: list[str] | None = None, freshness: str | None = None) -> list[dict]:
    if not quota.available("youcom"):
        return []
    got = await quota.acquire_key("youcom", purpose)
    if not got:
        return []
    account, key = got
    body: dict = {"query": query, "count": count, "safesearch": "strict" if safe else "off"}
    if region and region.upper() in COUNTRIES:
        body["country"] = region.upper()
    if include_domains:
        body["include_domains"] = include_domains
    if freshness:
        body["freshness"] = freshness
    try:
        r = await _http().post(URL, json=body, headers={"X-API-Key": key})
    except Exception as e:
        logger.warning(f"request failed: {e}")
        return []
    if r.status_code in (401, 402, 403, 429):
        quota.pause(account)
        logger.error(f"status={r.status_code} body={r.text[:200]}")
        return []
    if r.status_code != 200:
        logger.warning(f"status={r.status_code} body={r.text[:200]}")
        return []
    web = ((r.json() or {}).get("results") or {}).get("web") or []
    logger.info(f"ok q={query!r} {len(web)} results ({purpose})")
    return web


async def you_web(query: str, region: str = "global", safe: bool = False) -> list[dict]:
    out = []
    for it in await _search(query, region, "web", safe):
        if it.get("url") and it.get("title"):
            snippet = it.get("description") or " ".join(it.get("snippets") or [])
            out.append({"title": it["title"], "url": it["url"], "snippet": snippet[:400],
                        "date": it.get("page_age"), "thumbnail": it.get("thumbnail_url") or None, "source": "youcom"})
    return out


async def you_images(query: str, region: str = "global", safe: bool = False) -> list[dict]:
    """Pictures of the pages You.com finds (one picture per page)."""
    out = []
    for it in await _search(query, region, "media", safe):
        img = it.get("thumbnail_url")
        if img and it.get("url"):
            out.append({"url": img, "alt": it.get("title", ""), "page_url": it["url"],
                        "page_title": it.get("title", ""), "thumbnail": img, "width": None, "height": None,
                        "source": "youcom"})
    return out


# Pages that are one video (not a channel, playlist or profile).
_VIDEO_PAGE = re.compile(
    r"(youtube\.com/(watch\?|shorts/)|youtu\.be/|vimeo\.com/\d+|dailymotion\.com/video/|"
    r"tiktok\.com/@[^/]+/video/|twitch\.tv/videos/|ted\.com/talks/)", re.I)
_YT_ID = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")


async def you_videos(query: str, region: str = "global", safe: bool = False) -> list[dict]:
    """The same web search limited to video sites, single videos only."""
    out = []
    for it in await _search(query, region, "media", safe, count=50, include_domains=VIDEO_SITES):
        url = it.get("url") or ""
        if not (url and it.get("title") and _VIDEO_PAGE.search(url)):
            continue
        thumb = it.get("thumbnail_url") or ""
        yt = _YT_ID.search(url)
        if not thumb and yt:
            thumb = f"https://i.ytimg.com/vi/{yt.group(1)}/hqdefault.jpg"
        out.append({"url": url, "title": it["title"], "page_url": url,
                    "thumbnail_url": thumb, "duration": None,
                    "publisher": (urlparse(url).hostname or "").removeprefix("www."),
                    "date": (it.get("page_age") or "")[:10] or None, "views": None, "source": "youcom"})
    return out
