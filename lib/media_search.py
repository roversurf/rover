"""
Images / videos / news search with the same speed model as web search:
shared cache first, then free engines + Rover's own index on a deadline,
Brave only for the tab the user is actually looking at (and only within
budget), SerpAPI only in the background for popular queries.
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from typing import Awaitable, Callable

from lib import cache, quota
from metasearch import live
from metasearch.engines import braveapi, serpapi, youcom

CFG = {
    "img": {"deadline": 1.0, "fresh": 24 * 3600, "enough": 120, "page": 100},
    "vid": {"deadline": 1.6, "fresh": 6 * 3600, "enough": 20, "page": 30},
    "news": {"deadline": 0.9, "fresh": 10 * 60, "enough": 30, "page": 20},
}
WEIGHTS = {"google": 3, "braveapi": 4, "youcom": 3, "youtube": 3, "yandeximg": 3, "braveimg": 2, "bing_day": 3, "ddg_day": 3, "bing": 2, "ddg": 2, "yahoo": 1, "rover": 1,
           "bingimg1": 2, "bingimg2": 2, "bingimg3": 1, "bingimg4": 1}
GOOD = {"img": 40, "vid": 10, "news": 8}
ENRICH_EVERY = 3 * 24 * 3600


def _ddgs(kind: str, backend: str, q: str, region: str, safe: bool) -> list[dict]:
    from ddgs import DDGS
    timelimit = None
    if kind == "news" and backend.endswith(":day"):
        backend, timelimit = backend.split(":")[0], "d"
    kw = {"backend": backend, "max_results": 100 if kind == "img" else 50,
          "safesearch": "on" if safe else "off"}
    if timelimit:
        kw["timelimit"] = timelimit
    if region and region not in ("global", "all"):
        kw["region"] = f"{region.lower()}-{region.lower()}"
    try:
        d = DDGS(timeout=4)
        items = list({"img": d.images, "vid": d.videos, "news": d.news}[kind](q, **kw) or [])
    except Exception:
        return []
    src = ("ddg" if backend == "duckduckgo" else backend) + ("_day" if timelimit else "")
    out = []
    for i in items:
        if kind == "img" and i.get("image"):
            out.append({"url": i["image"], "alt": i.get("title", ""), "page_url": i.get("url", ""),
                        "page_title": i.get("title", ""), "thumbnail": i.get("thumbnail", ""),
                        "width": _int(i.get("width")), "height": _int(i.get("height")), "source": src})
        elif kind == "vid" and i.get("content"):
            imgs = i.get("images") or {}
            out.append({"url": i["content"], "title": i.get("title", ""), "page_url": i["content"],
                        "thumbnail_url": imgs.get("large") or imgs.get("medium") or imgs.get("small") or "",
                        "duration": i.get("duration") or None, "publisher": i.get("publisher") or i.get("uploader"),
                        "date": (i.get("published") or "")[:10] or None,
                        "views": _int((i.get("statistics") or {}).get("viewCount")), "source": src})
        elif kind == "news" and i.get("url"):
            out.append({"title": i.get("title", ""), "url": i["url"], "snippet": (i.get("body") or "")[:300],
                        "date": _iso_date(i.get("date") or ""), "source_name": i.get("source") or "",
                        "thumbnail": i.get("image") or "", "source": src})
    return out


_REL = re.compile(r"(\d+)\s*(minute|min|hour|hr|day|week|month|dakika|dk|saat|gün|gun|hafta|ay)", re.I)
_REL_SECONDS = {"minute": 60, "min": 60, "dakika": 60, "dk": 60, "hour": 3600, "hr": 3600, "saat": 3600,
                "day": 86400, "gün": 86400, "gun": 86400, "week": 604800, "hafta": 604800, "month": 2592000, "ay": 2592000}


def _iso_date(raw: str) -> str:
    """ISO timestamps pass through; "2 hours ago" / "3 gün önce" become real timestamps."""
    raw = (raw or "").strip()
    if not raw or re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        return raw
    m = _REL.search(raw)
    if not m:
        return raw
    from datetime import datetime, timedelta, timezone
    secs = int(m.group(1)) * _REL_SECONDS[m.group(2).lower()]
    return (datetime.now(timezone.utc) - timedelta(seconds=secs)).isoformat(timespec="minutes")


def _int(v):
    try:
        return int(v)
    except Exception:
        return None


FREE = {
    # Four Bing Images pages in parallel (~140 pictures in about half a second).
    "img": ["bingimg1", "bingimg2", "bingimg3", "bingimg4", "duckduckgo", "yandeximg", "braveimg"],
    "vid": ["duckduckgo", "youtube"],
    # ":day" = the same engine asked for the last 24 hours only
    "news": ["bing", "duckduckgo", "yahoo"],
}

_YT_DATA = __import__("re").compile(r"var ytInitialData = (\{.*?\});</script>")


def _youtube(q: str, region: str) -> list[dict]:
    """YouTube's own search page (free, ~1 s, 20 videos with duration/channel/views)."""
    import json
    import requests
    hl = region.lower() if region and region not in ("global", "all") else "en"
    try:
        r = requests.get("https://www.youtube.com/results", params={"search_query": q, "hl": hl},
                         headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                                                "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
                                  "Accept-Language": f"{hl},en;q=0.8"},
                         cookies={"CONSENT": "YES+1"}, timeout=4)
        m = _YT_DATA.search(r.text)
        if not m:
            return []
        data = json.loads(m.group(1))
    except Exception:
        return []
    out = []

    def walk(o):
        if isinstance(o, dict):
            v = o.get("videoRenderer")
            if v and v.get("videoId"):
                vid = v["videoId"]
                views = "".join(ch for ch in (v.get("viewCountText") or {}).get("simpleText", "") if ch.isdigit())
                out.append({
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "title": "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs", [])),
                    "page_url": f"https://www.youtube.com/watch?v={vid}",
                    "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                    "duration": (v.get("lengthText") or {}).get("simpleText"),
                    "publisher": ((v.get("ownerText") or {}).get("runs") or [{}])[0].get("text"),
                    "date": (v.get("publishedTimeText") or {}).get("simpleText"),
                    "views": int(views) if views else None, "source": "youtube",
                })
                return
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(data)
    return out


_IUSC = re.compile(r'class="iusc"[^>]*\sm="([^"]+)"')
_MIMG = re.compile(r'class="mimg[^"]*"[^>]*?height="(\d+)"[^>]*?width="(\d+)"')


def _bing_images_page(q: str, region: str, safe: bool, first: int) -> list[dict]:
    """One page (35) of Bing Images, with the thumbnail's width/height (same aspect
    ratio as the picture), so the grid can lay it out before it loads."""
    import html as _html
    import json
    import requests
    params = {"q": q, "first": first, "count": 35, "mmasync": 1, "adlt": "strict" if safe else "off"}
    if region and region not in ("global", "all"):
        params.update({"setmkt": f"{region.lower()}-{region.upper()}", "cc": region.upper()})
    try:
        r = requests.get("https://www.bing.com/images/async", params=params, timeout=4,
                         cookies={"SRCHHPGUSR": "ADLT=STRICT" if safe else "ADLT=OFF"}, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"})
        text = r.text
    except Exception:
        return []
    out = []
    blocks = text.split('class="iusc"')[1:]
    for blk in blocks:
        m = _IUSC.search('class="iusc"' + blk[:4000])
        if not m:
            continue
        try:
            d = json.loads(_html.unescape(m.group(1)))
        except Exception:
            continue
        if not d.get("murl"):
            continue
        dim = _MIMG.search(blk[:6000])
        out.append({"url": d["murl"], "alt": d.get("t", ""), "page_url": d.get("purl", ""), "page_title": d.get("t", ""),
                    "thumbnail": d.get("turl", ""), "width": int(dim.group(2)) if dim else None,
                    "height": int(dim.group(1)) if dim else None, "source": "bing"})
    return out


# A scraper that gets rate-limited or a captcha is left alone for a while.
_cooldown: dict[str, float] = {}


def _blocked(name: str) -> bool:
    return _cooldown.get(name, 0) > time.time()


def _block(name: str, seconds: int = 600):
    _cooldown[name] = time.time() + seconds


_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_YANDEX_HOSTS = {"tr": ("yandex.com.tr", "gorsel"), "ru": ("yandex.ru", "images"), "by": ("yandex.by", "images"),
                 "kz": ("yandex.kz", "images"), "ua": ("yandex.ua", "images")}


def _yandex_images(q: str, region: str, safe: bool) -> list[dict]:
    """Yandex Images: the picture list is a JSON blob in the page's data-state."""
    import html as _html
    import json
    import requests
    host, path = _YANDEX_HOSTS.get((region or "").lower(), ("yandex.com", "images"))
    if _blocked("yandeximg"):
        return []
    try:
        r = requests.get(f"https://{host}/{path}/search", params={"text": q, "family": "yes" if safe else "no"},
                         timeout=4, headers={"User-Agent": _UA, "Accept-Language": "tr,en;q=0.8"})
        text = r.text
    except Exception:
        return []
    if r.status_code != 200 or "captcha" in r.url:
        _block("yandeximg")
        return []
    out, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            if o.get("origUrl") and o["origUrl"] not in seen:
                seen.add(o["origUrl"])
                snip = o.get("snippet") or {}
                thumb = o.get("image") or ""
                out.append({"url": o["origUrl"], "alt": o.get("alt") or snip.get("title", ""),
                            "page_url": snip.get("url", ""), "page_title": snip.get("title", ""),
                            "thumbnail": ("https:" + thumb) if thumb.startswith("//") else thumb,
                            "width": _int(o.get("origWidth") or o.get("width")),
                            "height": _int(o.get("origHeight") or o.get("height")), "source": "yandex"})
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for m in re.finditer(r'data-state="([^"]+)"', text):
        raw = m.group(1)
        if "origUrl" not in raw:
            continue
        try:
            walk(json.loads(_html.unescape(raw)))
        except Exception:
            continue
    return out


_BRAVE_THUMB = re.compile(r'thumbnail:\{src:"([^"]+)",alt:[^,]*,height:(\d+),width:(\d+)')
_JS_STR = r'"((?:[^"\\]|\\.)*)"'


def _js(s: str) -> str:
    import json
    try:
        return json.loads(f'"{s}"')
    except Exception:
        return s


def _brave_images(q: str, region: str, safe: bool) -> list[dict]:
    """Brave Search images page: results are JS objects inside the page."""
    import requests
    params = {"q": q}
    if safe:
        params["safesearch"] = "strict"
    if _blocked("braveimg"):
        return []
    try:
        r = requests.get("https://search.brave.com/images", params=params, timeout=4,
                         headers={"User-Agent": _UA, "Accept-Language": "tr,en;q=0.8"})
        text = r.text
    except Exception:
        return []
    if r.status_code != 200:
        _block("braveimg")
        return []
    out, seen = [], set()
    for m in _BRAVE_THUMB.finditer(text):
        before = text[max(0, m.start() - 2500):m.start()]
        titles = re.findall(r'title:' + _JS_STR + r',url:"(https?://[^"]+)"', before)
        if not titles:
            continue
        title, page = titles[-1]
        after = text[m.end():m.end() + 800]
        orig = re.search(r'properties:\{url:"(https?://[^"]+)"', after)
        img = orig.group(1) if orig else m.group(1)
        if img in seen:
            continue
        seen.add(img)
        out.append({"url": img, "alt": _js(title), "page_url": page, "page_title": _js(title),
                    "thumbnail": m.group(1), "width": _int(m.group(3)), "height": _int(m.group(2)),
                    "source": "brave"})
    return out


def _free(kind: str, backend: str, q: str, region: str, safe: bool) -> list[dict]:
    if backend == "youtube":
        return _youtube(q, region)
    if backend == "yandeximg":
        return _yandex_images(q, region, safe)
    if backend == "braveimg":
        return _brave_images(q, region, safe)
    if kind == "img" and backend.startswith("bingimg"):
        page = int(backend[7:] or 1)
        return _bing_images_page(q, region, safe, 1 + (page - 1) * 35)
    return _ddgs(kind, backend, q, region, safe)


def _src_name(backend: str) -> str:
    name, _, period = backend.partition(":")
    return ("ddg" if name == "duckduckgo" else name) + ("_day" if period else "")


def _ts(item: dict) -> float:
    from datetime import datetime
    raw = (item.get("date") or "").replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(raw).timestamp()
    except Exception:
        return 0.0


_LOGOISH = re.compile(r"(logo|favicon|opengraph|og[-_]image|og[-_]default|/icons?/|sprite|placeholder|avatar|banner[-_]default)", re.I)
# Real image search engines whose relevance is trusted (titles may not repeat the
# query: "hentai" art is titled by its characters). Scraped Bing is not: it answers
# bot-flagged requests with pictures about something else.
_TRUSTED_IMG = {"braveapi", "google", "prev", "yandeximg", "yandex"}
# Words that ask for pictures but say nothing about the subject ("kedi resimleri" is about "kedi").
_IMAGE_WORDS = re.compile(r"^(resim\w*|fotograf\w*|foto\w*|gorsel\w*|image\w*|photo\w*|picture\w*|pic|pics|"
                          r"wallpaper\w*|duvar|kagidi|hd|4k|png|jpg|jpeg|cizim\w*|drawing\w*)$")


def _by_source(results: list) -> dict[str, list]:
    """A stored list back into per-engine lists (so a junk engine can still be dropped).
    You.com page pictures (mostly logos) are no longer used for images."""
    out: dict[str, list] = {}
    for it in results:
        src = it.get("source") or "prev"
        if src != "youcom":
            out.setdefault(src, []).append(it)
    return out


def _clean_images(sources: dict[str, list], q: str) -> dict[str, list]:
    """Images about the query only:
    - logos, site icons and share cards are dropped;
    - an engine whose pictures are mostly about something else (a bot-flagged
      Bing answering "2023 seçimi" with cat colouring pages) is dropped for this query;
    - with enough on-topic pictures, the off-topic ones go too."""
    toks = [t for t in live.query_tokens(q) if not _IMAGE_WORDS.match(t)]
    stems = [live._stem(t) for t in toks]
    need = len(stems) if len(stems) <= 2 else max(2, round(len(stems) * 0.75))

    def on_topic(it):
        if not stems:
            return True
        return live._matches({"title": it.get("alt"), "snippet": it.get("page_title"), "url": it.get("page_url")},
                             stems) >= need

    def logo(it):
        # Only the file's path counts: Yandex serves every thumbnail from
        # "avatars.mds.yandex.net", which is not an avatar.
        from urllib.parse import urlparse
        paths = " ".join(urlparse(u).path for u in (it.get("url") or "", it.get("thumbnail") or "") if u)
        w, h = it.get("width") or 0, it.get("height") or 0
        return bool(_LOGOISH.search(paths)) or (w and h and min(w, h) < 100)

    out, total_on = {}, 0
    for name, items in sources.items():
        items = [it for it in (items or []) if not logo(it)]
        if not items:
            continue
        hits = sum(1 for it in items if on_topic(it))
        if name not in _TRUSTED_IMG and len(items) >= 4 and hits / len(items) < 0.3:
            print(f"[IMG] dropped off-topic {name} for {q!r} ({hits}/{len(items)})", flush=True)
            continue
        out[name] = items
        total_on += hits
    if total_on >= 30:  # plenty on topic: scraped off-topic pictures go (image APIs are trusted)
        out = {n: (v if n in _TRUSTED_IMG else [it for it in v if on_topic(it)]) for n, v in out.items()}
    return out


def _merge(kind: str, sources: dict[str, list], q: str | None = None) -> list[dict]:
    """Interleave sources by weight, drop duplicates. Images: cleaned first, and a
    picture several engines found comes first. News: newest first among the last
    48 hours (relevance order kept within), older stories after them."""
    if kind == "img" and q:
        sources = _clean_images(sources, q)
    out = _merge_weighted(kind, sources)
    if kind == "img":
        found_by: dict[str, int] = {}
        for items in sources.values():
            for k in {live.url_key(it.get("url", "")) for it in items or []}:
                found_by[k] = found_by.get(k, 0) + 1
        out = sorted(out, key=lambda it: -min(found_by.get(live.url_key(it.get("url", "")), 1), 2))
    if kind == "news":
        import time as _t
        cutoff = _t.time() - 48 * 3600
        recent = sorted([n for n in out if _ts(n) >= cutoff], key=_ts, reverse=True)
        older = [n for n in out if _ts(n) < cutoff]
        out = recent + older
    return out


def _merge_weighted(kind: str, sources: dict[str, list]) -> list[dict]:
    order = sorted(sources, key=lambda s: -WEIGHTS.get(s, 1))
    idx = {s: 0 for s in order}
    seen, out = set(), []
    while True:
        progressed = False
        for s in order:
            items = sources[s] or []
            take = WEIGHTS.get(s, 1)
            while take and idx[s] < len(items):
                it = items[idx[s]]
                idx[s] += 1
                k = live.url_key(it.get("url", ""))
                if not k or k in seen:
                    continue
                seen.add(k)
                out.append(it)
                take -= 1
                progressed = True
        if not progressed:
            return out


async def _brave(kind, q, region, safe):
    fn = {"img": braveapi.brave_images, "vid": braveapi.brave_videos, "news": braveapi.brave_news}[kind]
    return await fn(q, region, safe)


async def _serp(kind, q, region):
    if kind == "img":
        return await serpapi.google_images(q, region)
    if kind == "news":
        return await serpapi.google_news(q, region)
    if kind == "vid":
        return await serpapi.google_videos(q, region)
    return []


def _storable(sources: dict) -> dict:
    return {k: v for k, v in sources.items() if k not in live.NON_STORABLE and v}


def _brave_key(kind: str, key: str) -> str:
    return f"media:{kind}:{key}"


def brave_media(kind: str, key: str) -> list:
    """Brave's images/videos/news for this search, if still in RAM (never stored)."""
    from lib import brave_mem
    got = brave_mem.get(_brave_key(kind, key))
    return got[0] if got else []


async def search(kind: str, q: str, region: str, safe: bool, page: int, active: bool,
                 rover: Callable[[], Awaitable[list]]) -> dict:
    cfg = CFG[kind]
    t0 = time.time()
    region = (region or "global").lower()
    key = cache.make_key(kind, q, region, safe)
    entry = await cache.get(kind, key)
    if entry and entry["quality"] >= 1:
        cache.note_hit(kind, key)
        weak = entry["quality"] < GOOD[kind]
        if kind == "news" and not weak:
            weak = not any(_ts(n) > time.time() - 86400 for n in entry["data"]["results"][:20])
        if (entry["age"] > cfg["fresh"] or weak) and await cache.claim_refresh(kind, key, 90):
            asyncio.create_task(_refresh(kind, key, q, region, safe, rover, entry["data"]))
        if quota.serpapi_everywhere() and (entry.get("hits", 0) >= 2 or weak) and kind in ("img", "news") \
                and quota.available("serpapi") \
                and (entry["enriched_age"] is None or entry["enriched_age"] > ENRICH_EVERY):
            asyncio.create_task(_enrich(kind, key, q, region, entry["data"]))
        # A weak entry is searched again when the tab is actually looked at, but not
        # one that a live search wrote a minute ago (that would repeat paid calls).
        if not (weak and active and page == 1 and entry["age"] > 60):
            results = entry["data"]["results"]
            mem = brave_media(kind, key)
            if kind == "img":  # cleaned on read too (lists stored before the filter existed)
                results = _merge(kind, {**({"braveapi": mem} if mem else {}), **_by_source(results)}, q)
            elif mem:
                results = _merge(kind, {"braveapi": mem, "prev": results}, q)
            if kind != "img" or len(results) >= 10:
                return _page(results, page, cfg, t0, True)
            # Almost nothing left after cleaning (a junk engine filled the stored list):
            # never answer with an empty tab, search again (Brave on the open tab).

    data = await cache.single_flight(f"{kind}:{key}", lambda: _live(kind, key, q, region, safe, active, rover))
    return _page(data, page, cfg, t0, False)


def _page(results: list, page: int, cfg: dict, t0: float, cached: bool) -> dict:
    n = cfg["page"]
    return {"results": results[(page - 1) * n: page * n], "total": len(results),
            "took_ms": round((time.time() - t0) * 1000, 2), "cached": cached}


async def _live(kind, key, q, region, safe, active, rover):
    loop = asyncio.get_running_loop()
    cfg = CFG[kind]
    tasks = {_src_name(b): loop.run_in_executor(live._executor, _free, kind, b, q, region, safe)
             for b in FREE[kind]}
    tasks["rover"] = asyncio.ensure_future(_safe(rover()))
    if active and quota.available("brave"):
        tasks["braveapi"] = asyncio.ensure_future(_brave(kind, q, region, safe))
    if active and kind == "vid" and quota.available("youcom"):
        # You.com on the video tab (its image API is not open to this key; its page
        # pictures are mostly site logos, so the image tab doesn't use them).
        tasks["youcom"] = asyncio.ensure_future(youcom.you_videos(q, region, safe))
    prev = await cache.get(kind, key)
    had_google = bool(prev and prev["age"] < cfg["fresh"] and any(
        r.get("source") == "google" for r in prev["data"].get("results", [])))
    if not had_google and quota.available("serpapi") and quota.serpapi_everywhere():
        # Google (SerpAPI) on media tabs only in test mode; Brave covers the open tab.
        tasks["google"] = asyncio.ensure_future(_serp(kind, q, region))

    def enough(res):
        return sum(len(v or []) for v in res.values()) >= cfg["enough"] and len(res) >= 2

    t_start = loop.time()
    sources = await live.collect(tasks, t_start + quota.search_deadline(cfg["deadline"]), done_when=enough)
    if kind == "news":
        fresh = [n for v in sources.values() for n in (v or []) if _ts(n) > time.time() - 86400]
        waiting = {k: tasks[k] for k in ("google", "braveapi") if k in tasks and k not in sources}
        if not fresh and waiting and not os.getenv("SEARCH_DEADLINE"):
            # Nothing from the last 24 hours yet: worth a short wait for the news APIs.
            sources.update(await live.collect(waiting, t_start + 3.0))
    if kind == "img":
        # Images: one picture is not an answer. Wait (up to ~3 s) for ~30 clean ones.
        def clean_count(r):
            return sum(len(v) for v in _clean_images(r, q).values())
        pending = {k: v for k, v in tasks.items() if k not in sources}
        if pending and clean_count(sources) < 30:
            sources.update(await live.collect(pending, t_start + 3.0,
                                              done_when=lambda r: clean_count({**sources, **r}) >= 30))
    if not any(v for v in sources.values()):
        # Nothing yet (Bing images take ~0.8 s from here): wait for the first
        # results rather than showing an empty tab.
        pending = {k: v for k, v in tasks.items() if k not in sources}
        if pending:
            sources.update(await live.first_results(pending, t_start + 12.0))
    if sources.get("braveapi"):
        from lib import brave_mem
        brave_mem.put(_brave_key(kind, key), sources["braveapi"], {})
    results = _merge(kind, sources, q)
    stored = _merge(kind, _storable(sources), q)
    if stored:
        await cache.put(kind, key, q, {"results": stored}, quality=len(stored))
    if (kind == "img" and active and len(results) < 20 and "google" not in tasks and not had_google
            and quota.available("serpapi")):
        tasks["google"] = asyncio.ensure_future(_serp(kind, q, region))  # stored by _finish when it lands
    asyncio.create_task(_finish(kind, key, q, tasks, sources, stored))
    print(f"[{kind.upper()}] miss q={q!r} {len(results)}r "
          f"{ {k: len(v or []) for k, v in sources.items()} }", flush=True)
    return results


async def _safe(coro):
    try:
        return await asyncio.wait_for(coro, 1.5)
    except Exception:
        return []


async def _finish(kind, key, q, tasks, sources, stored):
    try:
        pending = {k: v for k, v in tasks.items() if k not in sources}
        got, best = dict(sources), len(stored)
        # Store after every source that lands, so the next search already has
        # Google/Brave even while a slow scraper is still running.
        async for late in live.as_landed(pending, asyncio.get_running_loop().time() + 5):
            got.update(late)
            if late.get("braveapi"):
                from lib import brave_mem
                brave_mem.put(_brave_key(kind, key), late["braveapi"], {})
            new = _merge(kind, _storable(got), q)
            if len(new) > best:
                await cache.put(kind, key, q, {"results": new}, quality=len(new))
                best = len(new)
    except Exception as e:
        print(f"[{kind.upper()}] finish error: {e}", flush=True)


async def _refresh(kind, key, q, region, safe, rover, old):
    try:
        loop = asyncio.get_running_loop()
        tasks = {_src_name(b): loop.run_in_executor(live._executor, _free, kind, b, q, region, safe)
                 for b in FREE[kind]}
        tasks["rover"] = asyncio.ensure_future(_safe(rover()))
        sources = _storable(await live.collect(tasks, loop.time() + 6))
        if not sources:
            return
        prev = [r for r in old.get("results", []) if r.get("source") not in live.NON_STORABLE]
        merged = _merge(kind, {**sources, "prev": [r for r in old.get("results", [])
                                                  if r.get("source") not in live.NON_STORABLE] if kind != "news" else []}, q)
        if kind != "news":  # news must be replaced, not padded with old stories
            have = {live.url_key(r.get("url", "")) for r in merged}
            merged += [r for r in prev if live.url_key(r.get("url", "")) not in have]
        await cache.put(kind, key, q, {**old, "results": merged}, quality=len(merged))
    except Exception as e:
        print(f"[{kind.upper()}] refresh error: {e}", flush=True)


_enriching: set[str] = set()


async def _enrich(kind, key, q, region, old):
    if key in _enriching:
        return
    _enriching.add(key)
    try:
        got = await _serp(kind, q, region)
        if not got:
            return
        prev = [r for r in old.get("results", []) if r.get("source") not in live.NON_STORABLE]
        merged = _merge(kind, {"google": got, "prev": prev}, q)
        await cache.put(kind, key, q, {**old, "results": merged}, quality=len(merged), enriched=True)
        print(f"[{kind.upper()}] enriched q={q!r} +{len(got)} via serpapi", flush=True)
    finally:
        _enriching.discard(key)
