"""
Sitelinks: the 4-6 sub-pages shown under the first result when someone
searches for a site by name ("yusuf ipek me" -> yusufipek.me: Yazılar,
Bülten, Hakkında…).

Built in the background from the site's own navigation (header / nav links of
its homepage, with each page's meta description) and cached per host for a
week, so they appear instantly from then on. Results from the same host that
are already in the result list are used too.
"""
from __future__ import annotations

import asyncio
import re
import unicodedata
from urllib.parse import urljoin, urlparse

import httpx

from lib import cache

NS = "sitelinks"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
_building: set[str] = set()
_SKIP_TEXT = re.compile(r"^(login|log in|sign in|sign up|register|giriş|kayıt|ara|search|menu|menü|home|ana sayfa|anasayfa|"
                        r"en|tr|de|fr|rss|cookie|çerez|privacy|gizlilik|terms|kvkk|skip to content|#)$", re.I)


def _fold(t: str) -> str:
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("ı", "i"))
    return "".join(c for c in t if not unicodedata.combining(c) and c.isalnum())


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def is_navigational(q: str, url: str) -> bool:
    """The query names this site, and the result is its homepage (or a top-level page)."""
    p = urlparse(url)
    if p.path.strip("/").count("/") > 0:
        return False
    host = host_of(url)
    label = _fold(host.rsplit(".", 1)[0]) if "." in host else _fold(host)
    full = _fold(host)
    fq = _fold(q)
    if not fq or len(label) < 3:
        return False
    return fq in (label, full) or (label in fq and len(label) / len(fq) >= 0.6) or (fq in full and len(fq) / len(full) >= 0.6)


async def cached(host: str) -> list[dict]:
    entry = await cache.get(NS, cache.make_key(NS, host), timeout=0.05)
    return (entry or {}).get("data", {}).get("links", []) if entry and entry["age"] < 7 * 86400 else []


def schedule(host: str, url: str):
    if host in _building:
        return
    _building.add(host)
    asyncio.create_task(_build(host, url))


async def _build(host: str, url: str):
    try:
        root = f"{urlparse(url).scheme or 'https'}://{urlparse(url).netloc}/"
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0, connect=2.0), follow_redirects=True,
                                     headers={"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"}) as c:
            r = await c.get(root)
            if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
                return
            links = await asyncio.to_thread(_nav_links, r.text[:800_000], str(r.url), host)
            # A short description for each link, from its page (in parallel, best effort).
            async def describe(link):
                try:
                    rr = await c.get(link["url"])
                    if rr.status_code == 200:
                        link["snippet"] = _meta_description(rr.text[:300_000])
                except Exception:
                    pass
                return link
            links = await asyncio.gather(*[describe(l) for l in links[:6]])
        await cache.put(NS, cache.make_key(NS, host), host, {"links": list(links)}, quality=len(links))
        print(f"[SITELINKS] {host}: {len(links)} links", flush=True)
    except Exception as e:
        print(f"[SITELINKS] {host} failed: {e}", flush=True)
    finally:
        _building.discard(host)


def _nav_links(html: str, base: str, host: str) -> list[dict]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    areas = soup.select("header nav, nav, header, [role=navigation]") or [soup]
    seen, out = set(), []
    for area in areas:
        for a in area.find_all("a", href=True):
            text = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            if not (2 <= len(text) <= 40) or _SKIP_TEXT.match(text):
                continue
            href = urljoin(base, a["href"]).split("#")[0]
            p = urlparse(href)
            if p.scheme not in ("http", "https") or host_of(href) != host or p.path in ("", "/"):
                continue
            key = p.path.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"title": text, "url": href, "snippet": ""})
            if len(out) >= 8:
                return out
    return out


def _meta_description(html: str) -> str:
    m = re.search(r'<meta[^>]+(?:name|property)=["\'](?:og:)?description["\'][^>]*content=["\']([^"\']{10,300})', html, re.I) \
        or re.search(r'<meta[^>]+content=["\']([^"\']{10,300})["\'][^>]*(?:name|property)=["\'](?:og:)?description', html, re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:160] if m else ""
