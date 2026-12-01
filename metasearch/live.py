"""
Live metasearch: asks many engines at once and returns whatever is good
enough before a hard deadline. Engines that answer late keep running in
the background so their results can still be merged into the cache.

Free engines are HTML scrapers (metasearch/other_engines.py). They are
flaky (bot checks, timeouts), so each one has a health record: an engine
that keeps failing is skipped for a while instead of slowing every search.
"""
from __future__ import annotations

import asyncio
import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

# Engines whose results may be shown live but must never be stored.
NON_STORABLE = {"braveapi", "brave"}

# Ranking weight per source (Reciprocal Rank Fusion).
WEIGHTS = {
    "google": 1.5, "braveapi": 1.3, "bing_serp": 1.25, "youcom": 1.25, "startpage": 1.2, "bing": 1.1, "brave": 1.1,
    "ddg": 1.0, "yandex": 0.95, "ecosia": 0.9, "yahoo": 0.9, "mojeek": 0.7,
    "ask": 0.6, "vuhuv": 0.6, "rover": 0.55,
}

_executor = ThreadPoolExecutor(max_workers=64, thread_name_prefix="engine")
_local = threading.local()


def _rms():
    """One scraper set per thread: keeps HTTP connections warm, no shared state."""
    rms = getattr(_local, "rms", None)
    if rms is None:
        from metasearch.other_engines import RMSrespect
        rms = RMSrespect()
        _local.rms = rms
    # Bing starts serving odd results to sessions that keep cookies.
    for parser in (rms.bing, rms.ddg, rms.startpage, rms.yahoo, rms.brave, rms.ecosia, rms.ask, rms.vuhuv):
        try:
            parser.session.cookies.clear()
        except Exception:
            pass
    return rms


def _ddgs_text(backend: str):
    def run(q: str, region: str):
        from ddgs import DDGS
        kw = {"backend": backend, "max_results": 20}
        if region and region not in ("global", "all"):
            kw["region"] = f"{region.lower()}-{region.lower()}"
        try:
            items = DDGS(timeout=4).text(q, **kw)
        except Exception:
            return []
        return [{"title": i.get("title", ""), "url": i.get("href", ""), "snippet": i.get("body", ""),
                 "source": backend} for i in items or []]
    return run


ENGINES = {
    # name: (callable(query, region) -> list, used on the hot path?)
    "bing": (lambda q, r: _rms()._search_bing(q, False, r), True),
    "ddg": (lambda q, r: _rms()._search_ddg(q, False, r), True),
    "brave": (lambda q, r: _rms()._search_brave(q), True),
    "startpage": (lambda q, r: _rms()._search_startpage(q), True),
    "ecosia": (lambda q, r: _rms()._search_ecosia(q), True),
    "yahoo": (lambda q, r: _rms()._search_yahoo(q), True),
    "ask": (lambda q, r: _rms()._search_ask(q), True),
    "vuhuv": (lambda q, r: _rms()._search_vuhuv(q), True),
    # Slow (1-2 s) but free and good: only for background refreshes and the bot.
    "yandex": (_ddgs_text("yandex"), False),
    "mojeek": (_ddgs_text("mojeek"), False),
}


def _bing_page(q: str, region: str, first: int) -> list[dict]:
    from urllib.parse import quote
    if region and region not in ("global", "all"):
        url = (f"https://www.bing.com/search?q={quote(q)}&setmkt={region.lower()}-{region.upper()}"
               f"&cc={region.upper()}&setlang={region.lower()}&first={first}")
    else:
        url = f"https://www.bing.com/search?q={quote(q)}&setmkt=en-US&cc=US&setlang=en&first={first}"
    rms = _rms()
    html = rms.bing.fetch(url)
    return rms.bing.parse(html) if html else []


def deep_pages(q: str, region: str, have: dict[str, list]) -> dict[str, list]:
    """Pages 2-4 of the engines that answered (background only; spaced out so the
    scrapers don't get the IP blocked). Results are appended to the engine's own
    list, so they rank below its first page."""
    extra: dict[str, list] = {}
    if have.get("bing") and health.usable("bing"):
        got: list = []
        for first in (11, 21, 31):
            page = _bing_page(q, region, first)
            if not page:
                break
            got += page
            time.sleep(0.4)
        if got:
            extra["bing"] = got
    if have.get("yandex") and health.usable("yandex"):
        from ddgs import DDGS
        try:
            more = DDGS(timeout=6).text(q, backend="yandex", max_results=50) or []
            extra["yandex"] = [{"title": i.get("title", ""), "url": i.get("href", ""), "snippet": i.get("body", ""),
                                "source": "yandex"} for i in more]
        except Exception:
            pass
    return extra


class _Health:
    """Skip engines that keep failing; probe them again after a cooldown."""

    def __init__(self):
        self.fails: dict[str, int] = {}
        self.until: dict[str, float] = {}
        self.latency: dict[str, float] = {}

    def usable(self, name: str) -> bool:
        return self.until.get(name, 0) <= time.time()

    def record(self, name: str, ok: bool, took: float):
        prev = self.latency.get(name, took)
        self.latency[name] = prev * 0.7 + took * 0.3
        if ok:
            self.fails[name] = 0
            return
        n = self.fails.get(name, 0) + 1
        self.fails[name] = n
        if n >= 4:
            self.until[name] = time.time() + min(900, 60 * 2 ** (n - 4))

    def snapshot(self) -> dict:
        now = time.time()
        return {n: {"latency": round(self.latency.get(n, 0), 2), "fails": self.fails.get(n, 0),
                    "cooldown": max(0, round(self.until.get(n, 0) - now))} for n in ENGINES}


health = _Health()


def _run_engine(name: str, query: str, region: str) -> list[dict]:
    t0 = time.time()
    try:
        res = ENGINES[name][0](query, region) or []
    except Exception:
        res = []
    for r in res:
        r["source"] = name
    health.record(name, bool(res), time.time() - t0)
    return res


def start_engines(query: str, region: str, hot_only: bool = True) -> dict[str, asyncio.Future]:
    loop = asyncio.get_running_loop()
    tasks = {}
    for name, (_, hot) in ENGINES.items():
        if hot_only and not hot:
            continue
        if not health.usable(name):
            continue
        tasks[name] = loop.run_in_executor(_executor, _run_engine, name, query, region or "global")
    return tasks


async def collect(tasks: dict[str, asyncio.Future], deadline: float, done_when=None) -> dict[str, list]:
    """Wait until `deadline` (loop time) or until done_when(results) says enough."""
    results: dict[str, list] = {}
    pending = {fut: name for name, fut in tasks.items() if not fut.done()}
    for name, fut in tasks.items():
        if fut.done() and not fut.cancelled() and fut.exception() is None:
            results[name] = fut.result()
    loop = asyncio.get_running_loop()
    while pending:
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        done, _ = await asyncio.wait(pending.keys(), timeout=remaining, return_when=asyncio.FIRST_COMPLETED)
        for fut in done:
            name = pending.pop(fut)
            try:
                results[name] = fut.result()
            except Exception:
                results[name] = []
        if done_when and done_when(results):
            break
    return results


async def as_landed(tasks: dict[str, asyncio.Future], deadline: float):
    """Yield {name: results} each time pending sources land, until `deadline`,
    so late results can be stored the moment they arrive."""
    pending = dict(tasks)
    while pending:
        got = await collect(pending, deadline, done_when=lambda r: bool(r))
        if not got:
            return
        for k in got:
            pending.pop(k, None)
        yield got


async def first_results(tasks: dict[str, asyncio.Future], deadline: float) -> dict[str, list]:
    """Wait for the first source with something in it (never answer with an empty page)."""
    return await collect(tasks, deadline, done_when=lambda r: any(isinstance(v, list) and v for v in r.values()))


# ── Merging ────────────────────────────────────────────────────────────────

DISCUSSION_HOSTS = ("news.ycombinator.com", "reddit.com", "stackoverflow.com", "stackexchange.com", "superuser.com",
                    "eksisozluk.com", "technopat.net", "forum.donanimhaber.com", "github.com")

_TRACKING = re.compile(r"^(utm_|fbclid|gclid|yclid|mc_|ref_src|_ga)")
_BREADCRUMB = re.compile(r"\s*[›>»]\s*")


def clean_url(url: str) -> str:
    if not url:
        return ""
    url = _BREADCRUMB.split(url)[0].strip().replace(" ", "%20")
    if not url.startswith(("http://", "https://")):
        return ""
    try:
        p = urlparse(url)
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.match(k)]
        return urlunparse(p._replace(query=urlencode(q), fragment=""))
    except Exception:
        return url


def url_key(url: str) -> str:
    try:
        p = urlparse(url)
        host = (p.hostname or "").removeprefix("www.").removeprefix("m.")
        return host + p.path.rstrip("/").lower() + ("?" + p.query if p.query else "")
    except Exception:
        return url.rstrip("/")


_URLISH = re.compile(r"https?://|www\.|\.(com|net|org|tr|io|co|me|dev|app)(/|\b)", re.I)


def bad_title(title: str, url: str) -> bool:
    """Titles that are really an address, a breadcrumb or a URL slug
    ("site.comhttps://site.com", "yasam ›serkan-isminin-…", "watch")."""
    t = (title or "").strip()
    if len(t) < 3 or "http" in t.lower() or "›" in t or " > " in t:
        return True
    if " " not in t and (t.count("-") >= 2 or t.count(".") >= 1 or t.count("_") >= 1):
        return True
    path = [seg for seg in urlparse(url).path.split("/") if seg]
    if path and _fold(t) == _fold(path[-1].split(".")[0]) and " " not in t:
        return True
    host = (urlparse(url).hostname or "").removeprefix("www.")
    return _fold(t).replace(" ", "") in (_fold(host).replace(" ", ""), _fold(host.split(".")[0]))


def title_from(url: str, snippet: str) -> str:
    """A readable title when the engine gave none: the page slug, else the snippet."""
    from urllib.parse import unquote
    p = urlparse(url)
    segs = [unquote(x) for x in p.path.split("/") if x]
    for seg in reversed(segs):
        words = re.split(r"[-_]+", seg.split(".")[0])
        if len(words) >= 3 and not any(ch.isdigit() for ch in "".join(words[:2])):
            text = " ".join(words)
            return (text[:1].upper() + text[1:])[:90]
    snip = (snippet or "").strip()
    if snip:
        first = re.split(r"(?<=[.!?…])\s|\s[-|·]\s", snip)[0]
        if 8 <= len(first) <= 90:
            return first
    return (p.hostname or url).removeprefix("www.")


def tidy(text: str) -> str:
    """Engine text as people read it: HTML entities decoded (some engines send them
    encoded, even twice: "&Idot;LBER ORTAYLI", "&amp;#x27;") and spacing collapsed."""
    if not text:
        return ""
    if "&" in text:
        text = html.unescape(html.unescape(text))
    return re.sub(r"\s+", " ", text).strip()


def clean_title(title: str) -> str:
    title = tidy(title)
    if not title:
        return ""
    m = re.match(r"^.*?https?://[^›»>]+[›»>].*?(?:\.\.\.)?\s*(.*)", title)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return title.strip()


# Words that make a query a question but say nothing about the subject:
# "fazlı özlemiş kimdir" is about "fazlı özlemiş".
QUESTION_WORDS = {"kimdir", "kim", "nedir", "ne", "nerede", "neresi", "nasil", "nasıl", "neden", "nicin", "niçin",
                  "kac", "kaç", "hangi", "mi", "mı", "mu", "mü", "midir", "demek", "anlami", "anlamı",
                  "who", "what", "where", "how", "why", "when", "which", "is", "are", "was", "the", "of", "does", "do"}


def query_tokens(query: str) -> list[str]:
    toks = [w for w in re.findall(r"\w+", _fold(query)) if len(w) > 2]
    core = [w for w in toks if w not in {_fold(x) for x in QUESTION_WORDS}]
    return core or toks


def _fold(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("ı", "i"))
    return "".join(c for c in t if not unicodedata.combining(c))


def merge(sources: dict[str, list], limit: int = 200, query: str | None = None) -> list[dict]:
    """Reciprocal Rank Fusion: a page ranked high by several engines wins.
    With a query, pages that don't contain its words are pushed down (an engine
    sometimes returns pages about something else entirely)."""
    k = 8.0
    acc: dict[str, dict] = {}
    for name, items in sources.items():
        w = WEIGHTS.get(name, 0.7)
        for rank, it in enumerate(items or []):
            url = clean_url(it.get("url", ""))
            title = clean_title(it.get("title") or "")
            if not url or not title:
                continue
            key = url_key(url)
            score = w / (k + rank + 1)
            cur = acc.get(key)
            if cur is None:
                acc[key] = {
                    "title": title, "url": url, "snippet": tidy(it.get("snippet") or "")[:400],
                    "score": score, "sources": [name], "best_w": w, "date": it.get("date"),
                    "thumbnail": it.get("thumbnail") or None, "video": it.get("video") or None,
                }
                continue
            cur["score"] += score
            if name not in cur["sources"]:
                cur["sources"].append(name)
            snip = tidy(it.get("snippet") or "")
            if len(snip) > len(cur["snippet"]) and len(snip) <= 400:
                cur["snippet"] = snip
            if (w > cur["best_w"] and not bad_title(title, url)) or (bad_title(cur["title"], cur["url"]) and not bad_title(title, url)):
                cur["title"], cur["best_w"] = title, w
            if not cur.get("date") and it.get("date"):
                cur["date"] = it.get("date")
            for extra in ("thumbnail", "video"):
                if not cur.get(extra) and it.get(extra):
                    cur[extra] = it[extra]
    if query:
        toks = query_tokens(query)
        if toks:
            fq = "".join(toks)
            for r in acc.values():
                hay = _fold(f"{r['title']} {r['snippet']} {r['url']}").replace(" ", "")
                cov = sum(1 for t in toks if t in hay) / len(toks)
                r["_cov"] = cov
                # Squared: a page with every subject word ("fazlı" AND "özlemiş") beats
                # a page with only one of them by ~3x, whatever its engine rank.
                r["score"] *= 0.12 + 0.88 * cov * cov
                # Navigational query ("github", "yusuf ipek me"): the site's own homepage goes first.
                p = urlparse(r["url"])
                host = (p.hostname or "").removeprefix("www.")
                label = re.sub(r"[^a-z0-9]", "", _fold(host.rsplit(".", 1)[0]))
                if p.path.strip("/") == "" and label and (label == fq or (len(label) >= 4 and fq.startswith(label))):
                    r["score"] *= 3.0
                # A page whose title *is* the query ("Hacker News" -> "Hacker News").
                title_core = re.split(r"\s[|\-–—:]\s", r["title"])[0]
                if re.sub(r"[^a-z0-9]", "", _fold(title_core)) == fq:
                    r["score"] *= 2.5
    # Discussion sites (Hacker News, Reddit, Stack Overflow, Ekşi…) are what people
    # often want: a small lift so a matching thread isn't buried.
    for r in acc.values():
        host = (urlparse(r["url"]).hostname or "").removeprefix("www.")
        if any(host == h or host.endswith("." + h) for h in DISCUSSION_HOSTS):
            r["score"] *= 1.15
    for r in acc.values():
        if bad_title(r["title"], r["url"]):
            r["title"] = title_from(r["url"], r["snippet"])
    ranked = sorted(acc.values(), key=lambda r: r["score"], reverse=True)
    # With enough pages that mention the query, drop the ones that mention none of
    # its words at all ("enver paşa" -> a "Block Blast" game page from a bot-flagged engine).
    if query and sum(1 for r in ranked if r.get("_cov", 1) > 0) >= 6:
        ranked = [r for r in ranked if r.get("_cov", 1) > 0]
    ranked = ranked[:limit]
    for r in ranked:
        r.pop("_cov", None)
        r.pop("best_w", None)
        r["score"] = round(r["score"] * 1000, 3)
    return ranked


def prune_irrelevant(results: list[dict], query: str) -> list[dict]:
    """Same rule as merge(), for result lists that were stored before it existed."""
    toks = query_tokens(query)
    if not toks:
        return results
    def cov(r):
        hay = _fold(f"{r.get('title')} {r.get('snippet')} {r.get('url')}").replace(" ", "")
        return any(t in hay for t in toks)
    keep = [r for r in results if cov(r)]
    out = keep if len(keep) >= 6 else results
    # Full matches first (stable), so older stored lists also put the right pages on top.
    def full(r):
        hay = _fold(f"{r.get('title')} {r.get('snippet')} {r.get('url')}").replace(" ", "")
        return all(t in hay for t in toks)
    out = sorted(out, key=lambda r: 0 if full(r) else 1)
    # Stored lists from before the title repair existed.
    return [{**r, "title": title_from(r["url"], r.get("snippet", ""))} if bad_title(r.get("title", ""), r.get("url", "")) else r
            for r in out]


# Paid APIs answer as a real user would see the engine; scrapers get flagged as bots
# from some IPs and then return pages about something else entirely.
TRUSTED = ("braveapi", "google", "bing_serp", "youcom")


def _stem(tok: str) -> str:
    return tok[:max(4, len(tok) - 4)] if len(tok) >= 6 else tok


def _matches(r: dict, stems: list[str]) -> int:
    hay = _fold(f"{r.get('title')} {r.get('snippet')} {r.get('url')}").replace(" ", "")
    return sum(1 for t in stems if t in hay)


def drop_junk(sources: dict[str, list], query: str) -> dict[str, list]:
    """Drop a scraper's whole answer when it is about something else: fewer than
    30% of its results contain the query's subject (all words of a 1-2 word query,
    so "Her hareketiniz" doesn't make a Block Blast page match "basmacı hareketi").
    A scraper that shares sites with Brave/Google is on topic and stays."""
    toks = query_tokens(query)
    if not toks:
        return sources
    stems = [_stem(t) for t in toks]
    need = len(stems) if len(stems) <= 2 else max(2, round(len(stems) * 0.75))
    trusted_hosts = {(urlparse(r.get("url", "")).hostname or "").removeprefix("www.")
                     for n in TRUSTED for r in (sources.get(n) or [])}
    trusted_hosts.discard("")
    out = {}
    for name, items in sources.items():
        if not isinstance(items, list) or not items or name in TRUSTED or name == "rover":
            out[name] = items
            continue
        on_topic = sum(1 for r in items if _matches(r, stems) >= need) / len(items)
        shared = sum(1 for r in items if (urlparse(r.get("url", "")).hostname or "").removeprefix("www.") in trusted_hosts)
        if on_topic >= 0.3 or shared >= 2:
            out[name] = items
        else:
            print(f"[LIVE] dropped junk from {name} for {query!r} ({on_topic:.0%} on topic, {shared} shared)", flush=True)
    return out


def has_results(sources: dict) -> bool:
    return any(isinstance(v, list) and v for v in sources.values())


def storable(sources: dict[str, list], query: str | None = None) -> dict[str, list]:
    """What may be stored: never Brave. With a query, junk is removed first, while
    Brave's answer is still there to compare against."""
    if query:
        sources = drop_junk(sources, query)
    return {k: v for k, v in sources.items() if k not in NON_STORABLE and v}
