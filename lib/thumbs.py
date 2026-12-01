"""
Small pictures that show instantly: result thumbnails and book covers are fetched
and shrunk on the server ahead of time, then sent inside the response as tiny
WebP data URIs (a few KB each), so the browser has nothing left to download.

warm(urls) runs in the background when results / panels are stored; data_uri(url)
only reads what is ready (never waits on the network).
"""
from __future__ import annotations

import asyncio
import base64
import io
from collections import OrderedDict

import httpx

from lib import cache

NS = "thumb"
_mem: "OrderedDict[str, str]" = OrderedDict()   # url -> data URI ("" = could not be made)
_hash: dict[str, int] = {}                       # url -> 64-bit picture fingerprint (dHash)
_ar: dict[str, float] = {}                       # url -> width / height of the original
_tasks: dict[str, asyncio.Task] = {}
_pending: set[str] = set()
_client: httpx.AsyncClient | None = None
_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=2.0), follow_redirects=True,
                                    headers={"User-Agent": _UA}, limits=httpx.Limits(max_connections=20))
    return _client


def _remember(url: str, uri: str):
    _mem[url] = uri
    _mem.move_to_end(url)
    while len(_mem) > 5000:
        old, _ = _mem.popitem(last=False)
        _hash.pop(old, None)
        _ar.pop(old, None)


def fingerprint(url: str | None) -> int | None:
    """A 64-bit fingerprint of the picture: copies of the same photo (other site, other
    size, slight crop) differ by only a few bits."""
    return _hash.get(url) if url else None


def _ar_from_uri(uri: str) -> float | None:
    """The small picture keeps the original's proportions: read them from it."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
        return round(img.size[0] / img.size[1], 3) if img.size[1] else None
    except Exception:
        return None


def aspect(url: str | None) -> float | None:
    """Width / height of the picture (known once it has been prepared)."""
    if not url:
        return None
    if url not in _ar and _mem.get(url):
        ar = _ar_from_uri(_mem[url])  # prepared before proportions were stored
        if ar:
            _ar[url] = ar
    return _ar.get(url)


async def ready(urls: list[str], timeout: float) -> None:
    """Wait (at most `timeout`) for pictures that are being prepared right now."""
    pending = [_tasks[u] for u in urls if u in _tasks and not _tasks[u].done()]
    if pending and timeout > 0:
        await asyncio.wait(pending, timeout=timeout)


def same_picture(a: int | None, b: int | None, max_bits: int = 10) -> bool:
    return a is not None and b is not None and bin(a ^ b).count("1") <= max_bits


def data_uri(url: str | None) -> str | None:
    """The ready-made small picture, or None (then the page uses the original URL)."""
    return _mem.get(url) or None if url else None


async def load(urls: list[str]) -> None:
    """Bring already-made pictures of other workers into this one (one batch read)."""
    missing = [u for u in urls if u and u not in _mem]
    for u in missing[:30]:
        entry = await cache.get(NS, cache.make_key(NS, u), timeout=0.05)
        if entry:
            _remember(u, entry["data"].get("uri") or "")
            if entry["data"].get("hash") is not None:
                _hash[u] = entry["data"]["hash"]
            if entry["data"].get("ar"):
                _ar[u] = entry["data"]["ar"]


def _dhash(img) -> int:
    g = img.convert("L").resize((9, 8))
    px = list(g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (1 if px[row * 9 + col] > px[row * 9 + col + 1] else 0)
    return bits


def _shrink(raw: bytes, box: tuple[int, int]) -> tuple[str, int | None, float | None]:
    from PIL import Image
    img = Image.open(io.BytesIO(raw))
    img = img.convert("RGB")
    fp = _dhash(img)
    ar = round(img.size[0] / img.size[1], 3) if img.size[1] else None
    img.thumbnail(box)
    if min(img.size) < 24:
        return "", fp, ar
    out = io.BytesIO()
    img.save(out, "WEBP", quality=60, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode(), fp, ar


async def _make(url: str, box: tuple[int, int]):
    try:
        r = await _http().get(url)
        uri, fp, ar = "", None, None
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image") and len(r.content) < 6_000_000:
            uri, fp, ar = await asyncio.to_thread(_shrink, r.content, box)
        _remember(url, uri)
        if fp is not None:
            _hash[url] = fp
        if ar:
            _ar[url] = ar
        await cache.put(NS, cache.make_key(NS, url), url, {"uri": uri, "hash": fp, "ar": ar}, quality=1 if uri else 0)
    except Exception:
        _remember(url, "")
    finally:
        _pending.discard(url)
        _tasks.pop(url, None)


def warm(urls: list[str], box: tuple[int, int] = (184, 184)) -> None:
    """Make the small versions in the background (2x the shown size for sharp screens)."""
    for u in urls:
        if u and u.startswith("http") and u not in _mem and u not in _pending:
            _pending.add(u)
            try:
                _tasks[u] = asyncio.get_running_loop().create_task(_make(u, box))
            except RuntimeError:
                _pending.discard(u)
