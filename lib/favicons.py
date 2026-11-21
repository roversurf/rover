"""
Fast, correct favicons.

Keyed by the exact host name (www. stripped), never by a substring search:
the old lookup used `url LIKE '%domain%'`, so `x.com` could match
`dropbox.com` and show another site's icon (and it scanned the whole pages
table, which made icons slow).

Lookup order: worker memory -> Postgres `favicons` table -> providers raced
in parallel (Google, DuckDuckGo, Yandex, the site's /favicon.ico). The
first real image wins and is stored with its dominant colour. Search
results warm this cache in the background, so by the time the browser asks
for an icon it is usually already in memory.
"""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from urllib.parse import urlparse

import httpx

_mem: "OrderedDict[str, tuple[bytes, str, str | None, float]]" = OrderedDict()
MEM_MAX = 20000
NEGATIVE_TTL = 6 * 3600      # retry hosts without an icon after 6 h
STALE_AFTER = 30 * 86400
_inflight: dict[str, asyncio.Future] = {}
_client: httpx.AsyncClient | None = None
_ready = False

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36")


def host_of(url_or_host: str) -> str:
    s = (url_or_host or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = "https://" + s
    try:
        h = (urlparse(s).hostname or "").lower().rstrip(".")
    except Exception:
        return ""
    return h[4:] if h.startswith("www.") else h


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(2.5, connect=1.5), follow_redirects=True, verify=False,
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=30),
            headers={"User-Agent": UA, "Accept": "image/avif,image/webp,image/png,image/svg+xml,image/*,*/*;q=0.8"})
    return _client


async def _pool():
    from lib.db import Database
    return await Database.get_pool()


async def _ensure_table():
    global _ready
    if _ready:
        return
    from lib.db import run_ddl
    pool = await _pool()
    async with pool.acquire() as conn:
        await run_ddl(conn, """
            CREATE TABLE IF NOT EXISTS favicons (
                host TEXT PRIMARY KEY,
                icon BYTEA,
                content_type TEXT,
                color TEXT,
                source TEXT,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
    _ready = True


def _mem_put(host: str, icon: bytes, ct: str, color: str | None):
    _mem[host] = (icon, ct, color, time.time())
    _mem.move_to_end(host)
    while len(_mem) > MEM_MAX:
        _mem.popitem(last=False)


def _too_small(data: bytes) -> bool:
    """1x1 spacers and other placeholder images are not icons."""
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            return min(im.size) < 16
    except Exception:
        return False  # SVG or unknown format: let it through


def _looks_like_image(data: bytes, ct: str) -> bool:
    if len(data) < 60 or _too_small(data):
        return False
    head = data[:200].lstrip().lower()
    if head.startswith((b"<!doctype", b"<html", b"{", b"<?xml version") ) and b"<svg" not in data[:500].lower():
        return False
    if "text/html" in ct or "json" in ct:
        return False
    return True


def _color(data: bytes) -> str | None:
    try:
        from lib.favicon import ColorFinder
        return ColorFinder.get_main_color(data)
    except Exception:
        return None


async def _try(url: str, name: str, reject_status=(404,)) -> tuple[bytes, str, str] | None:
    try:
        r = await _get_client().get(url)
    except Exception:
        return None
    if r.status_code != 200:
        return None
    ct = r.headers.get("content-type", "image/png").split(";")[0].strip().lower() or "image/png"
    if ct in ("application/octet-stream", "text/plain"):
        ct = "image/svg+xml" if r.content.lstrip()[:4] == b"<svg" else "image/x-icon"
    if not _looks_like_image(r.content, ct):
        return None
    return r.content, ct, name


async def _google(host: str):
    # Google answers 404 (with a generic globe) for unknown hosts, so a 200 is a real icon.
    return await _try(f"https://www.google.com/s2/favicons?domain={host}&sz=64", "google")


async def _fetch(host: str) -> tuple[bytes, str, str] | None:
    """First real icon from any provider wins (fast); see _upgrade for quality."""
    tasks = [asyncio.ensure_future(a) for a in (
        _google(host),
        _try(f"https://icons.duckduckgo.com/ip3/{host}.ico", "ddg"),
        _try(f"https://favicon.yandex.net/favicon/v2/{host}?size=32&stub=0", "yandex"),
        _try(f"https://{host}/favicon.ico", "site"),
    )]
    try:
        for fut in asyncio.as_completed(tasks, timeout=3.0):
            try:
                res = await fut
            except Exception:
                continue
            if res:
                return res
    except asyncio.TimeoutError:
        pass
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
    return None


async def _upgrade(host: str):
    """Swap a small fallback icon for Google's 64 px one (sharper on retina screens)."""
    res = await _google(host)
    if res:
        await _store(host, *res)


async def _resolve(host: str) -> tuple[bytes, str, str | None] | None:
    res = await _fetch(host)
    if res and res[2] != "google":
        asyncio.ensure_future(_upgrade(host))
    icon, ct, source = (res if res else (b"", "", "none"))
    return await _store(host, icon, ct, source)


async def _store(host: str, icon: bytes, ct: str, source: str):
    color = _color(icon) if icon else None
    try:
        await _ensure_table()
        pool = await _pool()
        async with pool.acquire(timeout=2) as conn:
            await conn.execute(
                "INSERT INTO favicons (host, icon, content_type, color, source, updated_at) "
                "VALUES ($1, $2, $3, $4, $5, now()) ON CONFLICT (host) DO UPDATE SET "
                "icon = EXCLUDED.icon, content_type = EXCLUDED.content_type, color = EXCLUDED.color, "
                "source = EXCLUDED.source, updated_at = now()",
                host, icon or None, ct or None, color, source)
    except Exception as e:
        print(f"[FAVICONS] store failed for {host}: {e}", flush=True)
    _mem_put(host, icon, ct, color)
    return (icon, ct, color) if icon else None


async def get(url_or_host: str, wait: float = 3.0) -> tuple[bytes, str, str | None] | None:
    """(icon bytes, content type, colour) or None when the site has no icon."""
    host = host_of(url_or_host)
    if not host:
        return None
    m = _mem.get(host)
    if m:
        _mem.move_to_end(host)
        if m[0] or time.time() - m[3] < NEGATIVE_TTL:
            return (m[0], m[1], m[2]) if m[0] else None
    try:
        await _ensure_table()
        pool = await _pool()
        async with pool.acquire(timeout=0.5) as conn:
            row = await conn.fetchrow(
                "SELECT icon, content_type, color, EXTRACT(EPOCH FROM updated_at) AS t FROM favicons WHERE host = $1",
                host)
    except Exception:
        row = None
    if row is not None:
        icon = bytes(row["icon"]) if row["icon"] else b""
        if icon and _too_small(icon):
            icon = b""  # a placeholder stored before this check existed
        age = time.time() - float(row["t"])
        if icon or age < NEGATIVE_TTL:
            _mem_put(host, icon, row["content_type"] or "", row["color"])
            if icon and age > STALE_AFTER:
                _start(host)  # refresh in the background, serve the old one now
            return (icon, row["content_type"], row["color"]) if icon else None
    fut = _start(host)
    try:
        return await asyncio.wait_for(asyncio.shield(fut), wait)
    except Exception:
        return None


def _start(host: str) -> asyncio.Future:
    fut = _inflight.get(host)
    if fut is None:
        fut = asyncio.ensure_future(_resolve(host))
        _inflight[host] = fut
        fut.add_done_callback(lambda _f: _inflight.pop(host, None))
    return fut


def data_uri(url_or_host: str, max_bytes: int = 6000) -> str | None:
    """The icon as a data: URI if it is already in this worker's memory (no I/O),
    so it can ship inside the search response and paint with the results."""
    import base64
    m = _mem.get(host_of(url_or_host))
    if not m or not m[0] or len(m[0]) > max_bytes:
        return None
    ct = m[1] or "image/png"
    if ct in ("image/vnd.microsoft.icon", "image/x-icon", "image/ico"):
        ct = "image/x-icon"
    return f"data:{ct};base64,{base64.b64encode(m[0]).decode()}"


def warm(urls: list[str]):
    """Fetch icons for result hosts in the background (no waiting)."""
    for u in urls[:30]:
        host = host_of(u)
        if host and host not in _mem and host not in _inflight:
            asyncio.ensure_future(get(host, wait=5.0))
