"""
On-the-fly favicon resolution for search results.
Fetches real favicons from site HTML (link tags, apple-touch-icon, manifest).
Falls back to /favicon.ico only if HTML parsing yields nothing.
Saves discovered favicon_url back to DB+ES in the background.
"""
import asyncio
import logging
import re
from urllib.parse import urlparse, urljoin
from typing import Optional

import httpx

logger = logging.getLogger("favicon")

# In-memory cache to avoid redundant fetches within the same process lifetime
_cache: dict[str, str] = {}

# Icon quality ranking (higher = better)
_ICON_PRIORITY = {
    "apple-touch-icon": 5,
    "apple-touch-icon-precomposed": 4,
    "icon": 3,
    "shortcut icon": 2,
}

# Preferred sizes (descending quality)
_PREFERRED_SIZES = [180, 192, 144, 128, 96, 64, 48, 32]


def _parse_size(sizes_attr: str) -> int:
    """Extract max pixel dimension from sizes attribute like '64x64' or '128x128 64x64'."""
    best = 0
    for part in sizes_attr.lower().split():
        if "x" in part:
            try:
                w, h = part.split("x", 1)
                best = max(best, int(w), int(h))
            except (ValueError, IndexError):
                continue
    return best


def _pick_best_icon(icons: list[dict]) -> Optional[str]:
    """Pick the highest quality icon from parsed candidates."""
    if not icons:
        return None

    def score(icon: dict) -> tuple:
        rel = icon.get("rel", "icon").lower()
        priority = _ICON_PRIORITY.get(rel, 1)
        size = icon.get("size", 0)
        href = icon.get("href", "")
        # Prefer SVG > PNG > ICO
        ext_score = 3 if ".svg" in href else (2 if ".png" in href else 1)
        return (priority, size, ext_score)

    icons.sort(key=score, reverse=True)
    return icons[0].get("href")


async def _fetch_favicon_from_site(base_url: str) -> Optional[str]:
    """Fetch a page's HTML and extract the best favicon URL from link tags."""
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    try:
        async with httpx.AsyncClient(
            timeout=5.0,
            follow_redirects=True,
            headers={"User-Agent": "RoverBot/1.0"},
            verify=False,
        ) as client:
            # Fetch only the homepage head for speed
            resp = await client.get(origin, headers={"Range": "bytes=0-16384"})
            if resp.status_code >= 400:
                resp = await client.get(origin)

            html = resp.text[:32768]  # Only parse first 32KB

            # Parse link tags
            icons = []
            pattern = re.compile(
                r'<link\s+[^>]*rel=["\']([^"\']*icon[^"\']*)["\'][^>]*>',
                re.IGNORECASE
            )
            for match in pattern.finditer(html):
                tag = match.group(0)
                rel = match.group(1).lower().strip()

                href_match = re.search(r'href=["\']([^"\']+)["\']', tag, re.IGNORECASE)
                if not href_match:
                    continue

                href = href_match.group(1).strip()
                if not href or href.startswith("data:"):
                    continue

                # Resolve relative URLs
                href = urljoin(origin + "/", href)

                sizes_match = re.search(r'sizes=["\']([^"\']+)["\']', tag, re.IGNORECASE)
                size = _parse_size(sizes_match.group(1)) if sizes_match else 0

                icons.append({"rel": rel, "href": href, "size": size})

            best = _pick_best_icon(icons)
            if best:
                return best

            # Fallback: check /favicon.ico exists via HEAD request
            try:
                ico_resp = await client.head(f"{origin}/favicon.ico")
                if ico_resp.status_code < 400:
                    return f"{origin}/favicon.ico"
            except Exception:
                pass

    except Exception as e:
        logger.debug(f"Favicon fetch failed for {origin}: {e}")

    return None


async def _save_to_db(url: str, favicon_url: str):
    """Fire-and-forget: persist favicon_url to pages table."""
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE pages SET favicon_url = $1 WHERE url = $2 AND (favicon_url IS NULL OR favicon_url = '')",
                favicon_url, url
            )
    except Exception:
        pass


async def _save_to_es(url: str, favicon_url: str):
    """Fire-and-forget: persist favicon_url to ES document."""
    try:
        from lib.search_engine import get_es_client, INDEX_NAME
        es = get_es_client()
        await es.update_by_query(
            index=INDEX_NAME,
            body={
                "query": {"term": {"url.keyword": url}},
                "script": {"source": "ctx._source.favicon_url = params.fav", "params": {"fav": favicon_url}}
            },
            conflicts="proceed",
        )
    except Exception:
        pass


def ensure_favicon(hit: dict) -> Optional[str]:
    """
    Return a favicon_url for a search hit.
    If already cached/stored, return immediately.
    If missing, fetch from real site in background, cache, and save.
    For the FIRST request, returns a constructed /favicon.ico URL instantly
    while the real fetch happens in the background.
    """
    existing = hit.get("favicon_url")
    if existing:
        return existing

    url = hit.get("url", "")
    if not url:
        return None

    try:
        parsed = urlparse(url)
        domain_key = parsed.netloc
    except Exception:
        return None

    # Check in-memory cache
    if domain_key in _cache:
        return _cache[domain_key]

    # Construct immediate fallback from domain
    origin = f"{parsed.scheme}://{parsed.netloc}"
    fallback = f"{origin}/favicon.ico"

    # Fire off real fetch in background — will update cache, DB, and ES
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_bg_fetch_and_save(url, domain_key, origin))
    except RuntimeError:
        pass

    # Return fallback instantly (next request will get the real one from cache)
    _cache[domain_key] = fallback
    return fallback


async def _bg_fetch_and_save(url: str, domain_key: str, origin: str):
    """Background: fetch real favicon, update cache + DB + ES."""
    try:
        real = await _fetch_favicon_from_site(origin)
        if real:
            _cache[domain_key] = real
            await _save_to_db(url, real)
            await _save_to_es(url, real)
    except Exception:
        pass
