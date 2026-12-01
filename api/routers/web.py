"""
Web search.

Speed model:
1. Cache hit (shared across workers): answered in a few ms. If the entry is
   older than its freshness window, one background refresh runs and the next
   search shows the new results.
2. Cache miss: Rover's index, all free engines and (budget permitting) the
   Brave API run at once. The response is sent at the first "good enough"
   moment, at most ~0.9 s after the request. Engines that answer later are
   merged in the background and stored, so the next search is complete.
3. SerpAPI (Google/Yandex) never delays a response: popular or weak queries
   get upgraded in the background, including People Also Ask and related
   searches.

Brave results are shown live but never stored (see metasearch.live.NON_STORABLE).
"""
from __future__ import annotations

import asyncio
import os
from urllib.parse import urlparse
import re
import time
from typing import Optional

from fastapi import APIRouter, Query, Request

from api.models import SearchResponse, SearchResult, SpellCheckResponse, SpellcheckData
from api.spellcheck import spell_checker
from api.wiki import prewarm
from lib import cache, favicons, persist, quota
from lib.search_engine import search_pages
from metasearch import live
from metasearch.engines import braveapi, serpapi, youcom

router = APIRouter()

NS = "web"
PAGE_SIZE = 10
HOT_DEADLINE = 0.9          # seconds: the longest a first-time search may take
PREFETCH_DEADLINE = 1.4     # typing prefetch is not watched by anyone, it can wait a bit
HARD_DEADLINE = 12.0        # nothing to show yet: wait for the first real results (never an empty page)
BRAVE_WEAK_WAIT = 1.2       # free engines came back weak or off-topic: give Brave this long
BRAVE_WAIT = 1.8            # how long to wait for Brave when the free engines came back weak
BRAVE_MEM_TTL = 3600

def _brave_mem_put(key: str, results: list, extra: dict):
    """Brave results: RAM only (shared by all workers), one hour. Never stored."""
    from lib import brave_mem
    brave_mem.put(key, results, {"faq": extra.get("faq") or [], "discussions": extra.get("discussions") or []})


def _brave_mem_get(key: str) -> tuple[list, dict] | None:
    from lib import brave_mem
    return brave_mem.get(key)


GOOD_RESULTS = 8            # a stored entry with fewer results is "weak"
FRESH_SECONDS = 30 * 60     # normal queries
FRESH_TIMELY = 5 * 60       # news, weather, prices, scores ...
ENRICH_EVERY = 7 * 24 * 3600

_TIMELY = re.compile(
    r"\b(news|haber|son dakika|bugün|today|weather|hava|dolar|euro|altın|altin|bitcoin|btc|kur|"
    r"borsa|stock|price|fiyat|maç|mac|score|skor|live|canlı|canli|deprem|earthquake|election|seçim)\b",
    re.I)
_CYRILLIC = re.compile(r"[Ѐ-ӿ]")


def web_key(q: str, region: str = "global", date_filter=None, from_date=None, to_date=None, mode=None,
            sort="relevance", lens_sites=None, lens_exclude_sites=None, lens_keywords=None,
            lens_exclude_keywords=None, lens_file_type=None) -> str:
    # UI language is not part of the key: engines answer the same for every
    # interface language, and sharing entries raises the hit rate a lot.
    return cache.make_key(NS, q, (region or "global").lower(), date_filter, from_date, to_date, mode,
                          sort or "relevance", lens_sites, lens_exclude_sites, lens_keywords,
                          lens_exclude_keywords, lens_file_type)


def _fresh_window(q: str) -> int:
    return FRESH_TIMELY if _TIMELY.search(q) else FRESH_SECONDS


def _meta_query(q: str, mode, lens_sites, lens_exclude_sites, lens_keywords, lens_exclude_keywords, lens_file_type) -> str:
    mq = f'"{q}"' if mode == "verbatim" and not (q.startswith('"') and q.endswith('"')) else q
    def split(v):
        return [s.strip() for s in (v or "").split(",") if s.strip()]
    if split(lens_sites):
        mq += " " + " OR ".join(f"site:{s}" for s in split(lens_sites))
    if split(lens_exclude_sites):
        mq += " " + " ".join(f"-site:{s}" for s in split(lens_exclude_sites))
    if split(lens_keywords):
        mq += " " + " ".join(f'"{k}"' for k in split(lens_keywords))
    if split(lens_exclude_keywords):
        mq += " " + " ".join(f'-"{k}"' for k in split(lens_exclude_keywords))
    if lens_file_type and lens_file_type.lower() not in ("", "any"):
        mq += f" filetype:{lens_file_type.lower()}"
    return mq


async def _es(q: str, offset: int, size: int, opts: dict, timeout: float) -> dict:
    try:
        return await asyncio.wait_for(search_pages(
            query=q, offset=offset, size=size,
            date_filter=opts.get("date_filter"), from_date=opts.get("from_date"), to_date=opts.get("to_date"),
            mode=opts.get("mode"), sort_by=opts.get("sort") if opts.get("sort") not in (None, "relevance") else None,
            extra_filters=opts.get("extra_filters") or None, region=opts.get("region"),
            language=opts.get("language"), boost_urls=opts.get("boost_urls") or [],
        ), timeout)
    except Exception:
        return {"hits": [], "total": 0}


def _es_items(es: dict) -> list[dict]:
    return [{"title": h.get("title") or "", "url": h.get("url") or "", "snippet": (h.get("snippet") or "")[:400],
             "source": "rover", "date": h.get("crawled_at")} for h in es.get("hits", [])]


async def _spell(q: str, language: str | None, enabled: bool) -> str | None:
    if not enabled:
        return None
    try:
        c = await asyncio.wait_for(spell_checker.check(q, language or "tr"), timeout=0.45)
        return c if c and c.lower() != q.lower() else None
    except Exception:
        return None


# ── Live search (cache miss) ───────────────────────────────────────────────

async def _live(q: str, meta_q: str, opts: dict, use_brave: bool, prefetch: bool) -> dict:
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    hot = quota.search_deadline(HOT_DEADLINE)
    deadline = t0 + (PREFETCH_DEADLINE if prefetch else hot)
    region = opts.get("region") or "global"
    serp_extra: dict = {}

    tasks: dict[str, asyncio.Future] = live.start_engines(meta_q, region, hot_only=prefetch)
    brave_extra: dict = {}
    if use_brave and quota.available("brave"):
        async def brave_task():
            data = await braveapi.brave_web(meta_q, region, 1, opts.get("safe_search", False))
            brave_extra.update(data)
            return data.get("results", [])
        tasks["braveapi"] = asyncio.ensure_future(brave_task())
    if not prefetch:
        _schedule_threads(q, meta_q, opts)
    if use_brave and quota.available("youcom"):
        # You.com: up to 100 results for one call, stored like every non-Brave source.
        tasks["youcom"] = asyncio.ensure_future(youcom.you_web(meta_q, region, opts.get("safe_search", False)))
    prev = await cache.get(NS, opts["key"])
    had_google = bool(prev and prev["age"] < 6 * 3600 and any(
        "google" in (r.get("sources") or []) for r in prev["data"].get("results", [])))
    if not prefetch and not had_google and quota.serpapi_everywhere() and quota.available("serpapi"):
        # Test mode: Google (SerpAPI) on every real search. Whatever misses the
        # deadline is merged in the background and shows on the next search.
        async def google_task():
            g = await serpapi.google_web(meta_q, region, opts.get("language"), purpose="web")
            if g:
                serp_extra.update({k: g[k] for k in ("people_also_ask", "related_searches", "knowledge_graph", "answer_box")})
                return g["results"]
            return []
        tasks["google"] = asyncio.ensure_future(google_task())
    tasks["rover"] = asyncio.ensure_future(_es(q, 0, 30, opts, timeout=min(0.6, hot)))
    spell_task = asyncio.ensure_future(_spell(q, opts.get("language"), opts.get("spell_check", True)))

    def enough(res: dict) -> bool:
        elapsed = loop.time() - t0
        rover = res.get("rover")
        if isinstance(rover, dict):
            res["rover"] = _es_items(rover)
        engines_ok = [n for n, v in res.items() if v and n != "rover"]
        if len(res.get("braveapi") or []) >= 5 and (elapsed >= 0.3 or len(engines_ok) >= 2):
            return True
        unique = len({live.url_key(r.get("url", "")) for n in engines_ok for r in res[n]})
        return (len(engines_ok) >= 3 and unique >= 20) or unique >= 30

    raw = await live.collect(tasks, deadline, done_when=enough)

    def fix_rover(d: dict) -> dict:
        if isinstance(d.get("rover"), dict):
            d["rover"] = _es_items(d["rover"])
        return d

    fix_rover(raw)
    # Brave is the backbone (and paid for): if it is still on its way, wait for it
    # up to the deadline, and a bit longer when the free engines are weak or off-topic.
    if "braveapi" in tasks and "braveapi" not in raw:
        weak = _relevant(q, live.merge(live.drop_junk(raw, q), query=q)) < 3
        wait_until = t0 + (max(hot, BRAVE_WEAK_WAIT) if weak and not prefetch else hot)
        raw.update(await live.collect({"braveapi": tasks["braveapi"]}, wait_until))
    if not live.has_results(live.drop_junk(raw, q)):
        # Nothing on topic yet: never answer with an empty page while engines (or
        # Brave) are still on their way. Wait for the first real results instead.
        pending = {k: v for k, v in tasks.items() if k not in raw}
        if pending:
            raw.update(fix_rover(await live.collect(
                pending, t0 + HARD_DEADLINE,
                done_when=lambda r: live.has_results(live.drop_junk({**raw, **fix_rover(r)}, q)))))
    sources = live.drop_junk(raw, q)
    if not live.has_results(sources) and not prefetch:
        # Every engine answered and none of it is about the query: one SerpAPI call
        # (Google, 1 credit) before giving up.
        g = await _serp_web(meta_q, opts)
        if g and g["results"]:
            raw["google"] = sources["google"] = g["results"]
            serp_extra.update({k: g[k] for k in ("people_also_ask", "related_searches", "knowledge_graph", "answer_box")})
    if not live.has_results(sources):
        sources = raw  # last resort: partial matches beat an empty page
    results = live.merge(sources, query=q)
    spell = spell_task.result() if spell_task.done() and not spell_task.cancelled() else None
    if raw.get("braveapi"):
        # Brave results are never stored; they're kept in this worker's memory for
        # an hour so repeat searches show them too.
        _brave_mem_put(opts["key"], raw["braveapi"], brave_extra)

    stored = live.merge(live.storable(raw, q), query=q)
    # "full": a real search (Brave asked) built this entry. A typing prefetch only
    # used the free engines; its list is never shown as the final answer.
    data = {"results": stored, "spell": spell, "related_searches": serp_extra.get("related_searches") or [],
            "people_also_ask": serp_extra.get("people_also_ask") or [],
            "knowledge_graph": serp_extra.get("knowledge_graph"), "answer_box": serp_extra.get("answer_box"),
            "full": not prefetch}
    if stored or raw.get("braveapi"):
        await cache.put(NS, opts["key"], q, data, quality=len(stored))
        persist.enqueue(stored)

    # Keep collecting late engines (+ the slower Yandex) and upgrade the cache entry.
    asyncio.create_task(_finish_live(q, meta_q, opts, tasks, raw, spell_task, data, prefetch, serp_extra, brave_extra))

    took = (loop.time() - t0) * 1000
    print(f"[WEB] miss q={q!r} {len(results)}r {took:.0f}ms "
          f"src={ {k: len(v) for k, v in raw.items() if isinstance(v, list)} }", flush=True)
    return {
        **data, "results": results,
        "faq": brave_extra.get("faq") or [], "discussions": brave_extra.get("discussions") or [],
        "es_total": 0, "cached": False,
    }


_STOP = {"the", "a", "an", "of", "and", "ve", "ile", "bir", "de", "da", "in", "on", "for", "to", "is", "mi", "ne"}


def _fold(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", (text or "").lower().replace("ı", "i"))
    return "".join(c for c in t if not unicodedata.combining(c))


def _relevant(q: str, results: list[dict]) -> int:
    """How many results actually mention the query (most of its words)."""
    # Short words ("me", "de") match everything, so only words of 3+ letters count,
    # and a 1-2 word query needs all of them (a typo'd name must not pass on "ipek" alone).
    toks = [w for w in live.query_tokens(q) if w not in _STOP]
    if not toks:
        return len(results)
    need = len(toks) if len(toks) <= 2 else max(2, round(len(toks) * 0.75))
    n = 0
    for r in results[:10]:
        hay = _fold(f"{r.get('title')} {r.get('snippet')} {r.get('url')}")
        if sum(1 for t in toks if t in hay) >= need:
            n += 1
    return n


async def _correction(q: str, spell: str | None) -> str | None:
    """A close spelling of q that people actually search (spellchecker, then Google/DDG autocomplete)."""
    import difflib
    cands = [spell] if spell else []
    try:
        from api.routers.utils import _get_suggest_session, _fetch_google_suggest, _fetch_ddg_suggest
        sess = _get_suggest_session()
        g, d = await asyncio.wait_for(asyncio.gather(_fetch_google_suggest(sess, q), _fetch_ddg_suggest(sess, q),
                                                     return_exceptions=True), 0.8)
        for lst in (g, d):
            if isinstance(lst, list) and lst:
                cands.append(lst[0])
    except Exception:
        pass
    fq = _fold(q).strip()
    qset = set(fq.split())
    for c in cands:
        fc = _fold(c or "").strip()
        if not fc or fc == fq or len(fc.split()) != len(fq.split()):
            continue  # dropping/adding words ("... nedir" -> "...") is not a spelling fix
        if set(fc.split()) <= qset or qset <= set(fc.split()):
            continue
        if difflib.SequenceMatcher(None, fq, fc).ratio() >= 0.75:
            return c.strip()
    return None


async def _live_checked(q: str, meta_q: str, opts: dict, use_brave: bool, prefetch: bool) -> dict:
    """Live search; if the results don't match the query and a close spelling does
    better, show that spelling's results (Google's "Showing results for")."""
    data = await _live(q, meta_q, opts, use_brave, prefetch)
    if not prefetch and _relevant(q, data["results"]) < 3:
        # Weak even with Brave: SerpAPI (Google, 1 credit) in the background.
        # It is stored, so the next search and Commandra's summary already have it.
        _schedule_enrich(q, meta_q, opts, data)
    if not opts.get("spell_check", True) or opts.get("mode") == "verbatim" or meta_q != q:
        return data
    if _relevant(q, data["results"]) >= 3:
        return data
    if os.getenv("SEARCH_DEADLINE"):
        # Responses are capped: find the correction in the background, show it next time.
        if opts["key"] not in _fixing:
            _fixing.add(opts["key"])
            asyncio.create_task(_fix_cached(q, opts, data))
        return data
    fix = await _correction(q, data.get("spell"))
    if not fix:
        return data
    fixed_opts = {**opts, "key": web_key(fix, opts.get("region"))}
    fixed = await cache.single_flight(f"{fixed_opts['key']}:{int(bool(prefetch))}",
                                      lambda: _live(fix, fix, fixed_opts, use_brave, prefetch))
    if _relevant(fix, fixed["results"]) <= _relevant(q, data["results"]):
        return data
    # Remember the correction (a pointer, so no Brave results get stored under q).
    await cache.put(NS, opts["key"], q, {"redirect": fix}, quality=max(GOOD_RESULTS, len(fixed["results"])))
    print(f"[WEB] corrected {q!r} -> {fix!r}", flush=True)
    return {**fixed, "auto_corrected": fix}


_fixing: set[str] = set()


async def _fix_cached(q: str, opts: dict, data: dict):
    """A cached entry whose results don't match the query: look for a spelling that
    does better (free sources only) and store the correction for the next search."""
    try:
        fix = await _correction(q, data.get("spell"))
        if fix:
            fixed_opts = {**opts, "key": web_key(fix, opts.get("region"))}
            fixed = await cache.single_flight(f"{fixed_opts['key']}:1", lambda: _live(fix, fix, fixed_opts, False, True))
            if _relevant(fix, fixed["results"]) > _relevant(q, data.get("results", [])):
                await cache.put(NS, opts["key"], q, {"redirect": fix}, quality=max(GOOD_RESULTS, len(fixed["results"])))
                print(f"[WEB] corrected (cached) {q!r} -> {fix!r}", flush=True)
                return
        latest = await cache.get(NS, opts["key"])
        if latest and not latest["data"].get("redirect"):
            await cache.put(NS, opts["key"], q, {**latest["data"], "no_fix": True}, quality=latest["quality"])
    except Exception as e:
        print(f"[WEB] fix_cached error: {e}", flush=True)
    finally:
        _fixing.discard(opts["key"])


_EXTRAS = ("people_also_ask", "related_searches", "knowledge_graph", "answer_box", "featured")


def _with_prev(sources: dict, prev: list) -> dict:
    """Stored results back into per-engine lists (each under its first engine, in
    order), so a re-merge keeps their engine weights. A fresh answer from the same
    engine replaces its old list."""
    out = dict(sources)
    buckets: dict[str, list] = {}
    for r in prev:
        name = (r.get("sources") or ["prev"])[0]
        if name not in out:
            buckets.setdefault(name, []).append(r)
    out.update(buckets)
    return out


async def _put_web(q: str, opts: dict, data: dict, sources: dict, enriched: bool = False) -> dict | None:
    """Store a web entry merged with whatever is stored right now. Several background
    steps (late engines, You.com, SerpAPI enrichment, refreshes) finish in any order;
    none of them may wipe out what another one added."""
    latest = await cache.get(NS, opts["key"], fresh=True)
    ld = (latest or {}).get("data") or {}
    if ld.get("redirect"):
        return None  # a spelling correction replaced this entry
    prev = [r for r in ld.get("results", []) if not set(r.get("sources") or ["?"]) <= live.NON_STORABLE]
    stored = live.merge(live.storable(_with_prev(sources, prev), q), query=q)
    if not stored:
        return None
    new = {**ld, **data, "results": stored, "full": bool(ld.get("full") or data.get("full"))}
    for k in _EXTRAS:
        if not data.get(k) and ld.get(k):
            new[k] = ld[k]
    await cache.put(NS, opts["key"], q, new, quality=len(stored), enriched=enriched)
    persist.enqueue(stored)
    try:  # the pictures next to the first results: made now, ready when the page is opened
        from lib import thumbs
        thumbs.warm([r.get("thumbnail") for r in stored[:30] if r.get("thumbnail")], (336, 189))
    except Exception:
        pass
    return new


async def _redirected(key: str) -> bool:
    latest = await cache.get(NS, key, fresh=True)
    return bool(latest and latest["data"].get("redirect"))


async def _finish_live(q, meta_q, opts, tasks, sources, spell_task, data, prefetch=False, serp_extra=None,
                       brave_extra=None):
    try:
        region = opts.get("region") or "global"
        loop = asyncio.get_running_loop()
        pending = {k: v for k, v in tasks.items() if k not in sources}
        if pending:
            # Step 1: the sources that missed the response (Google via SerpAPI, Brave,
            # hot engines) go into the cache as soon as they land (~1-3 s).
            async for early in live.as_landed(pending, loop.time() + 3.5):
                if isinstance(early.get("rover"), dict):
                    early["rover"] = _es_items(early["rover"])
                if early.get("braveapi"):  # Brave missed the response: RAM copy for the next search
                    _brave_mem_put(opts["key"], early["braveapi"], brave_extra or {})
                sources = {**sources, **early}
                upd = await _put_web(q, opts, {**data, **{k: v for k, v in (serp_extra or {}).items() if v}}, sources)
                if upd:
                    data = upd
        # Step 2: slow engines (Yandex, Mojeek) and deeper pages, then store again.
        slow = live.start_engines(meta_q, region, hot_only=False)
        slow = {k: v for k, v in slow.items() if k not in tasks}
        pending = {k: v for k, v in tasks.items() if k not in sources}
        late = await live.collect({**pending, **slow}, loop.time() + 6.0)
        if isinstance(late.get("rover"), dict):
            late["rover"] = _es_items(late["rover"])
        all_sources = {**sources, **late}
        # As many results as the engines give: deeper pages, in the background.
        deep = await loop.run_in_executor(live._executor, live.deep_pages, meta_q, region,
                                          {k: v for k, v in all_sources.items() if isinstance(v, list)})
        for name, extra in deep.items():
            if name == "yandex":
                all_sources[name] = extra if len(extra) > len(all_sources.get(name) or []) else all_sources.get(name)
            else:
                all_sources[name] = (all_sources.get(name) or []) + extra
        spell = data.get("spell")
        if spell is None and spell_task.done() and not spell_task.cancelled():
            spell = spell_task.result()
        if serp_extra:  # Google's PAA / related searches arrived after the response
            data = {**data, **{k: v for k, v in serp_extra.items() if v}}
        new = await _put_web(q, opts, {**data, "spell": spell}, all_sources)
        if new:
            data = new
        stored = data.get("results", [])
        if len(stored) < GOOD_RESULTS and not prefetch:
            _schedule_enrich(q, meta_q, opts, data)
        if not prefetch:
            _schedule_featured(q, opts, data)
        if not prefetch and not data.get("people_also_ask"):
            # Build "People also ask" now so it is ready for the next search.
            from api.ai import schedule_paa
            asyncio.create_task(schedule_paa(q, data["results"], opts.get("language")))
    except Exception as e:
        print(f"[WEB] finish_live error: {e}", flush=True)


# ── Background refresh / enrichment ────────────────────────────────────────

async def _refresh(q: str, meta_q: str, opts: dict, old: dict):
    """Free engines only. Old results stay in the mix so a flaky engine can't empty the entry."""
    try:
        loop = asyncio.get_running_loop()
        tasks = live.start_engines(meta_q, opts.get("region") or "global", hot_only=False)
        tasks["rover"] = asyncio.ensure_future(_es(q, 0, 30, opts, timeout=2.0))
        sources = await live.collect(tasks, loop.time() + 6.0)
        if isinstance(sources.get("rover"), dict):
            sources["rover"] = _es_items(sources["rover"])
        if not live.storable(sources, q):
            return
        new = await _put_web(q, opts, {k: v for k, v in old.items() if k != "results"}, sources)
        if new:
            print(f"[WEB] refreshed q={q!r} {len(old.get('results', []))}->{len(new['results'])}", flush=True)
    except Exception as e:
        print(f"[WEB] refresh error: {e}", flush=True)


_featuring: set[str] = set()


def _schedule_featured(q: str, opts: dict, data: dict):
    """Featured snippet for question-like queries, built once in the background."""
    from lib import featured
    if "featured" in data or not featured.wants_snippet(q) or opts["key"] in _featuring:
        return
    if not data.get("results"):
        return
    _featuring.add(opts["key"])
    asyncio.create_task(_build_featured(q, opts, data))


async def _build_featured(q: str, opts: dict, data: dict):
    from lib import featured
    try:
        snip = featured.from_answer_box(data.get("answer_box")) or await featured.build(q, data["results"])
        latest = await cache.get(NS, opts["key"], fresh=True)  # the newest entry, not this worker's copy
        base = latest["data"] if latest else data
        if base.get("redirect"):
            return
        await cache.put(NS, opts["key"], q, {**base, "featured": snip or {}},
                        quality=len(base.get("results", [])))
        if snip:
            print(f"[WEB] featured snippet for {q!r} from {snip['url']}", flush=True)
    except Exception as e:
        print(f"[WEB] featured error: {e}", flush=True)
    finally:
        _featuring.discard(opts["key"])


_enriching: set[str] = set()


def _schedule_enrich(q: str, meta_q: str, opts: dict, data: dict, force: bool = False):
    if not quota.available("serpapi") or opts["key"] in _enriching:
        return
    _enriching.add(opts["key"])
    asyncio.create_task(_enrich(q, meta_q, opts, data))


async def _serp_web(meta_q: str, opts: dict) -> dict | None:
    """One SerpAPI credit. Every SerpAPI engine returns 10 organic results per call
    (Bing ignores count=50), so Google: same price, plus its PAA and related searches."""
    try:
        return await asyncio.wait_for(serpapi.google_web(meta_q, opts.get("region") or "global",
                                                         opts.get("language")), 6.0)
    except Exception:
        return None


async def _enrich(q: str, meta_q: str, opts: dict, data: dict):
    """Weak results: one SerpAPI call (Google), stored with its PAA / related searches."""
    try:
        latest = await cache.get(NS, opts["key"], fresh=True)
        if latest and latest["enriched_age"] is not None and latest["enriched_age"] < ENRICH_EVERY:
            return  # another worker just did it
        g = await _serp_web(meta_q, opts)
        if not g or not g["results"]:
            return
        extras = {k: g[k] for k in ("people_also_ask", "related_searches", "knowledge_graph", "answer_box") if g.get(k)}
        from lib import featured as _featured
        fb = _featured.from_answer_box(extras.get("answer_box"))
        if fb:
            extras["featured"] = fb
        # Merged with what is stored at this moment (other steps may have added results).
        new = await _put_web(q, opts, extras, {"google": g["results"]}, enriched=True)
        if not new:
            return
        try:
            from lib import search_bot
            search_bot.suggest_queries(new.get("related_searches", [])[:8], opts.get("region") or "global",
                                       opts.get("language"))
        except Exception:
            pass
        print(f"[WEB] enriched q={q!r} via serpapi google (+{len(g['results'])})", flush=True)
    except Exception as e:
        print(f"[WEB] enrich error: {e}", flush=True)
    finally:
        _enriching.discard(opts["key"])


# ── Discussions (Reddit first) ─────────────────────────────────────────────

_threading: set[str] = set()


def _reddit_title(title: str, url: str) -> str:
    title = live.tidy(title)
    if "reddit.com" in title.lower():
        title = ""  # "Bağlantı: reddit.com": the engine had no title -> the thread's own slug
    """Engines glue Reddit's breadcrumb to the title ("r › MechanicalKeyboardsWhich switch…",
    "16ouxry › whats_your_fav_switchWhat's your fav switch? : r/MK"): keep the real title."""
    m = re.search(r"/r/([^/]+)/comments/[^/]+/([^/?#]+)", url)
    t = title.strip()
    if "›" in t:
        t = t.split("›")[-1].strip()
    for prefix in ((m.group(1), m.group(2)) if m else ()):
        # only when glued on ("MechanicalKeyboards[guide]…"), not a title that starts with the word
        if len(prefix) > 3 and t.lower().startswith(prefix.lower()) and len(t) > len(prefix) + 3 \
                and not t[len(prefix)].isspace():
            t = t[len(prefix):].strip()
    t = re.sub(r"\s*[-–|]\s*Reddit\s*$", "", t, flags=re.I)
    t = re.sub(r"\s*[:\-–|]\s*r/\w+\s*$", "", t).strip()
    if len(t) < 5 and m:
        t = m.group(2).replace("_", " ").strip().capitalize()
    return t


def _reddit_search(meta_q: str, region: str) -> list[dict]:
    """Reddit threads about the query: `site:reddit.com` on the free engines that
    return Reddit pages (Brave, Yahoo, Yandex, DuckDuckGo), asked together."""
    from concurrent.futures import ThreadPoolExecutor, wait
    names = [n for n in ("brave", "yahoo", "yandex", "ddg") if live.health.usable(n)]
    pool = ThreadPoolExecutor(max_workers=max(1, len(names)), thread_name_prefix="reddit")
    futs = [pool.submit(live.ENGINES[n][0], f"{meta_q} site:reddit.com", region) for n in names]
    done, _ = wait(futs, timeout=6)
    pool.shutdown(wait=False)
    items = []
    for f in futs:  # engine order = priority order
        if f in done and not f.exception():
            items += f.result() or []
    toks = [t for t in live.query_tokens(meta_q) if t not in _STOP]
    need = len(toks) if len(toks) <= 2 else max(2, round(len(toks) * 0.75))
    # A text that several results share is an engine's placeholder ("the description of
    # this page is hidden"), not the thread's.
    from collections import Counter
    shared = {sn for sn, n in Counter((r.get("snippet") or "").strip() for r in items).items() if sn and n >= 2}
    out, seen = [], set()
    for r in items:
        url = r.get("url") or ""
        host = (urlparse(url).hostname or "").removeprefix("www.")
        if not (host == "reddit.com" or host.endswith(".reddit.com")) or "/comments/" not in url:
            continue
        if (r.get("snippet") or "").strip() in shared:
            r = {**r, "snippet": ""}
        # all the query's words (1-2 word queries): "uzi rapçi" is not Lil Uzi Vert's subreddit
        hay = _fold(f"{r.get('title')} {r.get('snippet')} {url}")
        if toks and sum(t in hay for t in toks) < need:
            continue
        k = live.url_key(url)
        if k in seen:
            continue
        seen.add(k)
        m = re.search(r"/r/([^/]+)/", url)
        out.append({"title": _reddit_title(live.clean_title(r.get("title") or ""), url), "url": live.clean_url(url),
                    "snippet": live.tidy(r.get("snippet") or "")[:300], "forum": f"r/{m.group(1)}" if m else "Reddit"})
    return out[:6]


def _schedule_threads(q: str, meta_q: str, opts: dict):
    """Look up Reddit threads once per query (stored; shown from the next response
    on if they aren't ready for this one, so the block never pops in)."""
    key = opts["key"]
    if key in _threading:
        return
    _threading.add(key)

    async def run():
        try:
            e = await cache.get("threads", key)
            if e and e["age"] < 24 * 3600:
                return
            loop = asyncio.get_running_loop()
            items = await loop.run_in_executor(live._executor, _reddit_search, meta_q, opts.get("region") or "global")
            await cache.put("threads", key, q, {"threads": items}, quality=len(items))
        except Exception as e:
            print(f"[WEB] threads error: {e}", flush=True)
        finally:
            _threading.discard(key)

    asyncio.create_task(run())


async def _discussions(data: dict, opts: dict) -> list[dict]:
    key = opts["key"]
    if opts.get("_thread_q"):
        # A name with several meanings: threads about the panel's own title ("Uzi rapçi"),
        # looked up once in the background and shown from the next search on.
        key = web_key(opts["_thread_q"], opts.get("region"))
        if not await cache.get("threads", key, timeout=0.1):
            _schedule_threads(opts["_thread_q"], opts["_thread_q"], {**opts, "key": key})
    entry = await cache.get("threads", key, timeout=0.1)
    reddit = (entry or {}).get("data", {}).get("threads") or []
    out, seen = [], set()
    from collections import Counter
    shared = {sn for sn, n in Counter((d.get("snippet") or "").strip() for d in reddit).items() if sn and n >= 2}
    reddit = [{**d, "title": _reddit_title(d.get("title", ""), d.get("url", "")),
               "snippet": "" if (d.get("snippet") or "").strip() in shared else live.tidy(d.get("snippet") or "")}
              for d in reddit]
    # Threads about another meaning of the name ("Lil Uzi Vert" when the panel is the
    # Turkish rapper Uzi): the other meanings are known from the panel's candidates.
    others = [_fold(n).replace(" ", "") for n in opts.get("_other_names") or [] if len(_fold(n).replace(" ", "")) > 3]
    if others:
        reddit = [d for d in reddit
                  if not any(o in _fold(f"{d.get('url')} {d.get('title')} {d.get('forum')}").replace(" ", "") for o in others)]
    # Threads stored before the stricter match: all the query's words (1-2 word queries).
    toks = [t for t in live.query_tokens(opts.get("_thread_q") or data.get("_q") or opts.get("_q") or "") if t not in _STOP]
    if toks:
        need = len(toks) if len(toks) <= 2 else max(2, round(len(toks) * 0.75))
        reddit = [d for d in reddit
                  if sum(t in _fold(f"{d.get('title')} {d.get('snippet')} {d.get('url')}") for t in toks) >= need]
    for d in reddit + (data.get("discussions") or []):  # Reddit first, then Brave's forum picks
        k = live.url_key(d.get("url", ""))
        if k and k not in seen:
            seen.add(k)
            out.append(d)
    return out[:6]


async def _safety(opts: dict, t_start: float) -> str | None:
    """The query's safety label, if known by the end of the response window
    (it runs in parallel with the search; repeat queries are cached)."""
    task = opts.get("safety_task")
    if task is None:
        return None
    if not task.done():
        left = 0.7 - (time.time() - t_start)
        try:
            await asyncio.wait_for(asyncio.shield(task), max(0.05, left))
        except Exception:
            return None
    try:
        return task.result()
    except Exception:
        return None


# ── Response building ──────────────────────────────────────────────────────

_VIDEO_PAGE = re.compile(r"(youtube\.com/(watch\?|shorts/)|youtu\.be/|vimeo\.com/\d+|dailymotion\.com/video/|"
                         r"twitch\.tv/videos/|ted\.com/talks/|tiktok\.com/@[^/]+/video/)", re.I)
_YT_ID = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")
# Pictures that are a site's logo / icon / share card, not a picture of the page.
_LOGO_PIC = re.compile(r"(logo|favicon|opengraph|og[-_]image|og[-_]default|/icons?/|sprite|placeholder|avatar|"
                       r"default[-_]?(image|thumb|share))", re.I)
_PLATFORMS = (("youtube.com", "YouTube"), ("youtu.be", "YouTube"), ("vimeo.com", "Vimeo"),
              ("dailymotion.com", "Dailymotion"), ("twitch.tv", "Twitch"), ("ted.com", "TED"), ("tiktok.com", "TikTok"))
# Queries where Google shows an images row / a videos row among the results.
_VISUAL = re.compile(r"\b(resim|resimleri|fotoğraf\w*|fotograf\w*|foto|görsel\w*|gorsel\w*|duvar kağıdı|wallpaper\w*|"
                     r"images?|photos?|pictures?|pics?|logo|png|jpg|çizim\w*|drawing\w*)\b", re.I)
_VIDEO_INTENT = re.compile(r"\b(izle|video\w*|klip|fragman\w*|trailer|şarkı\w*|sarki\w*|song|nasıl yapılır|nasil yapilir|"
                           r"how to|tutorial|maç özeti|mac ozeti|highlights|gameplay|inceleme|review|vlog|podcast)\b", re.I)
_IMAGE_HOSTS = ("pinterest.com", "unsplash.com", "pexels.com", "pixabay.com", "gettyimages.com", "istockphoto.com",
                "shutterstock.com", "commons.wikimedia.org", "flickr.com", "deviantart.com", "freepik.com")


_GLUED = re.compile(r"(?:[A-Z][a-z]+){4,}")  # 4+ capitalised words with no spaces between them


def _clean_snippet(text: str) -> str:
    """Navigation / footer text that engines sometimes take as the description:
    several words glued together ("AboutPressCopyrightContact usCreators...")."""
    return "" if _GLUED.search(text or "") else (text or "")


def _to_result(r: dict, links: list | None = None, vids: dict | None = None, sections: dict | None = None) -> SearchResult:
    url = r["url"]
    thumb = r.get("thumbnail")
    if thumb and _LOGO_PIC.search(urlparse(thumb).path):  # the file name, not the host
        thumb = None
    video = None
    if _VIDEO_PAGE.search(url):
        # Video page: its cover (YouTube's own for YouTube) plus duration / views /
        # channel from Brave or from the videos-tab results for the same video.
        meta = (vids or {}).get(live.url_key(url)) or {}
        v = r.get("video") or {}
        yt = _YT_ID.search(url)
        thumb = (f"https://i.ytimg.com/vi/{yt.group(1)}/hqdefault.jpg" if yt else None) or meta.get("thumbnail_url") or thumb
        host = (urlparse(url).hostname or "").lower()
        video = {"duration": v.get("duration") or meta.get("duration"), "views": v.get("views") or meta.get("views"),
                 "publisher": v.get("creator") or meta.get("publisher"), "date": meta.get("date") or r.get("date"),
                 "platform": next((name for h, name in _PLATFORMS if host.endswith(h)), None)}
    from lib import thumbs
    return SearchResult(title=live.tidy(r["title"]), url=url, snippet=_clean_snippet(live.tidy(r.get("snippet") or "")),
                        score=float(r.get("score") or 0), sources=r.get("sources") or [], date=r.get("date"),
                        sitelinks=links or [], favicon=favicons.data_uri(url),
                        thumbnail=(thumbs.data_uri(thumb) or thumb) if thumb else None, video=video,
                        sections=(sections or {}).get(live.url_key(url)) or [])


_media_jobs: dict[str, asyncio.Task] = {}


def _start_media(q: str, region: str, safe: bool):
    """Image, video and news searches start with the web search (free engines only; the
    tabs themselves add Brave when opened), so the collage videos, the rows and the news
    block can be part of the first answer instead of the next one."""
    from lib import media_search

    async def no_rover():
        return []

    for kind in ("img", "vid", "news"):
        job = f"{kind}|{q.strip().lower()}|{region}|{safe}"
        if job in _media_jobs and not _media_jobs[job].done():
            continue
        _media_jobs[job] = asyncio.ensure_future(
            media_search.search(kind, q.strip(), (region or "global").lower(), safe, 1, False, no_rover))
    if len(_media_jobs) > 500:
        for k in [k for k, t in _media_jobs.items() if t.done()]:
            _media_jobs.pop(k, None)


async def _media(kind: str, q: str, opts: dict, wait: float = 0.0) -> list[dict]:
    """The image / video / news tab's stored results for this query (never a live search
    here). wait: give a search started with this request a moment to finish."""
    from lib import media_search
    region = (opts.get("region") or "global").lower()
    safe = bool(opts.get("safe_search"))
    job = _media_jobs.get(f"{kind}|{q.strip().lower()}|{region}|{safe}")
    if wait > 0 and job is not None and not job.done():
        try:
            await asyncio.wait_for(asyncio.shield(job), wait)
        except Exception:
            pass
    key = cache.make_key(kind, q.strip(), region, safe)
    entry = await cache.get(kind, key, timeout=0.3)
    task = opts.get("safety_task")
    known_safe = bool(task and task.done() and not task.cancelled() and task.result() == "safe")
    if not entry and (not safe or known_safe):
        # A query a model found safe has the same pictures with safe search on or off:
        # use whichever list exists (never the unfiltered list for an unsafe query).
        entry = await cache.get(kind, cache.make_key(kind, q.strip(), region, not safe), timeout=0.3)
    stored = (entry or {}).get("data", {}).get("results", []) if entry else []
    mem = media_search.brave_media(kind, key)  # Brave's answer, RAM only
    if kind == "img":
        return media_search._merge(kind, {**({"braveapi": mem} if mem else {}), **media_search._by_source(stored)}, q)
    return media_search._merge(kind, {"braveapi": mem, "prev": stored}, q) if mem else stored


async def _top_news(q: str, opts: dict) -> list[dict]:
    """News about the query from the last 48 hours (the news tab's results), shown only
    when there are at least two: a person in the news, an event, a club after a match."""
    from lib import media_search
    toks = [t for t in live.query_tokens(q) if t not in _STOP]
    if not toks:
        return []
    need = len(toks) if len(toks) <= 2 else max(2, round(len(toks) * 0.75))
    cutoff = time.time() - 49 * 3600  # "2 gün önce" parses to exactly 48 h
    fresh = []
    for n in await _media("news", q, opts, wait=0.3):
        hay = _fold(f"{n.get('title')} {n.get('snippet')}")
        # News name a person by the surname ("Cumhurbaşkanı Erdoğan"): the query's last
        # word is enough, otherwise most of its words.
        about = (len(toks) >= 2 and len(toks[-1]) >= 4 and toks[-1] in hay) or sum(t in hay for t in toks) >= need
        if media_search._ts(n) >= cutoff and about:
            fresh.append({"title": n.get("title"), "url": n.get("url"), "source": n.get("source_name") or
                          (urlparse(n.get("url") or "").hostname or "").removeprefix("www."),
                          "date": n.get("date"), "thumbnail": n.get("thumbnail") or None})
    if len(fresh) < 2:
        return []
    from lib import thumbs  # their pictures ship inside the response too
    pics = [n["thumbnail"] for n in fresh[:3] if n.get("thumbnail")]
    await thumbs.load(pics)
    thumbs.warm(pics, (184, 184))
    return [{**n, "thumbnail": thumbs.data_uri(n.get("thumbnail")) or n.get("thumbnail")} for n in fresh[:3]]


async def _strips(q: str, results: list, page_items: list, opts: dict, has_entity: bool):
    """Images / videos rows inside the results, only for queries that call for them
    (as Google does) and only from stored tab results (so they never pop in later)."""
    imgs, vids = await asyncio.gather(_media("img", q, opts), _media("vid", q, opts))
    vid_map = {live.url_key(v.get("url", "")): v for v in vids}
    hosts = [(urlparse(r.get("url", "")).hostname or "").lower() for r in results[:10]]
    images_strip, videos_strip = [], []
    visual = bool(_VISUAL.search(q)) or sum(any(h.endswith(x) for x in _IMAGE_HOSTS) for h in hosts) >= 2
    if visual and not has_entity and len(imgs) >= 8:  # an entity already has its photo collage
        images_strip = [{"url": i.get("url"), "thumbnail": i.get("thumbnail") or i.get("url"),
                         "page_url": i.get("page_url"), "title": i.get("alt") or i.get("page_title") or "",
                         "width": i.get("width"), "height": i.get("height")} for i in imgs[:14]]
    video_pages = sum(1 for r in results[:10] if _VIDEO_PAGE.search(r.get("url", "")))
    if (video_pages >= 2 or _VIDEO_INTENT.search(q)) and len(vids) >= 3:
        shown = {live.url_key(r.get("url", "")) for r in page_items}
        videos_strip = [{"url": v.get("url"), "title": v.get("title", ""), "thumbnail": v.get("thumbnail_url"),
                         "duration": v.get("duration"), "publisher": v.get("publisher"), "date": v.get("date"),
                         "views": v.get("views")}
                        for v in vids if v.get("thumbnail_url") and live.url_key(v.get("url", "")) not in shown][:8]
    return images_strip, videos_strip, vid_map


async def _respond(q: str, data: dict, page: int, opts: dict, t_start: float, cached: bool) -> SearchResponse:
    results = live.prune_irrelevant(data.get("results", []), data.get("auto_corrected") or q)
    start = (page - 1) * PAGE_SIZE
    page_items = results[start:start + PAGE_SIZE]
    es_total = 0
    if len(page_items) < PAGE_SIZE:
        # Past what the engines returned: continue with Rover's own index.
        es_offset = max(0, start - len(results))
        es = await _es(q, es_offset, PAGE_SIZE * 2, opts, timeout=1.2)
        es_total = es.get("total", 0)
        seen = {live.url_key(r["url"]) for r in results}
        for it in _es_items(es):
            if len(page_items) >= PAGE_SIZE:
                break
            if it["url"] and live.url_key(it["url"]) not in seen:
                page_items.append({**it, "sources": ["rover"], "score": 0})
    fixed = data.get("auto_corrected")
    knowledge = None
    other_names: list[str] = []  # other meanings of the name (from the panel's candidates)
    thread_q: str | None = None  # "Uzi rapçi" for the panel "Uzi (rapçi)"
    wiki_sections: dict = {}     # the panel's article -> its section pills
    feat = None
    if page == 1:
        feat = data.get("featured") or None
        try:
            from api.wiki import cached_summary, wait_inflight
            # A lookup started while typing may be about to finish: wait a little for it
            # (otherwise the panel shows from the next search on, never popping in).
            left = 0.75 - (time.time() - t_start)
            if left > 0.05:
                await wait_inflight(fixed or q, left)
            kp = await asyncio.wait_for(cached_summary(fixed or q, opts.get("region")), 0.4)
            from api.wiki import localized
            kp = localized(fixed or q, kp, opts.get("language"))  # facts and text in the site's language
            # Only when the web agrees: a Wikipedia page must be among the top results.
            corroborated = False
            if kp:
                hosts = {live.url_key(r.get("url") or "").split("/")[0] for r in results[:10]}
                site_host = live.url_key(kp.get("website") or "").split("/")[0]
                # Shown only when the web agrees it's about this entity: this very article
                # (in any language) or its official site is in the top results. Some
                # Wikipedia page, or a name that merely equals the query ("Organize"), is not enough.
                titles = {_fold(t).replace("_", " ").strip() for t in
                          [kp.get("title", ""), kp.get("base_title", ""),
                           *[(v or {}).get("title", "") for v in (kp.get("by_lang") or {}).values()]] if t}

                def same_article(url: str) -> bool:
                    if "wikipedia.org/wiki/" not in url:
                        return False
                    from urllib.parse import unquote
                    return _fold(unquote(url.rsplit("/wiki/", 1)[-1])).replace("_", " ").strip() in titles

                # ... or one of its own profiles (Spotify artist page, YouTube channel, Instagram)
                own = {live.url_key(p.get("url") or "") for p in (kp.get("profiles") or []) + (kp.get("listen") or [])
                       if p.get("name") != "Web"}
                qid_page = f"wikidata.org/wiki/{kp.get('qid')}".lower() if kp.get("qid") else None

                def evidence(r) -> bool:
                    u = r.get("url") or ""
                    if "translate.google." in u and "u=" in u:  # a Wikipedia page opened through Google Translate
                        from urllib.parse import parse_qs, urlparse as _up
                        u = (parse_qs(_up(u).query).get("u") or [u])[0]
                    return (same_article(u) or bool(site_host and live.url_key(u).split("/")[0] == site_host)
                            or live.url_key(u) in own or bool(qid_page and qid_page in u.lower()))

                first_own = next((i for i, r in enumerate(results[:20]) if evidence(r)), None)
                corroborated = first_own is not None
                # Another entity with the same name whose page / profiles rank higher is what
                # the results mean ("Uzi": the rapper's Spotify and YouTube above the rifle).
                from api.wiki import fetch_article as _fa
                for c in kp.get("candidates") or []:
                    keys = {live.url_key(u) for u in c.get("urls") or []}
                    ct = _fold(c.get("title") or "").replace("_", " ").strip()
                    idx = next((i for i, r in enumerate(results[:20])
                                if live.url_key(r.get("url") or "") in keys
                                or ("wikipedia.org/wiki/" in (r.get("url") or "")
                                    and _fold(__import__("urllib.parse").parse.unquote((r.get("url") or "").rsplit("/wiki/", 1)[-1])).replace("_", " ").strip() == ct)), None)
                    if idx is not None and (first_own is None or idx < first_own):
                        print(f"[WEB] knowledge for {q!r}: results mean {c.get('title')!r}", flush=True)
                        _fa(fixed or q, c.get("lang") or "tr", c.get("title"), opts.get("region"))
                        corroborated = False
                        break
                if corroborated:
                    # Another Wikipedia article for the same name ranked higher ("Uzi" -> the rapper
                    # above the rifle): the results mean that one. Build it, show nothing now.
                    from urllib.parse import unquote as _uq
                    from api.wiki import title_matches as _tm
                    for r in results[:first_own]:
                        u = r.get("url") or ""
                        if "wikipedia.org/wiki/" in u and not same_article(u):
                            art = _uq(u.rsplit("/wiki/", 1)[-1]).replace("_", " ").split("#")[0]
                            if ":" not in art and _tm(fixed or q, art):
                                corroborated = False
                                print(f"[WEB] knowledge for {q!r}: results mean {art!r}, not {kp.get('title')!r}", flush=True)
                                break
                if not corroborated:
                    print(f"[WEB] knowledge for {q!r} skipped: not corroborated by the results", flush=True)
            if not kp or not corroborated:
                # The results link to a Wikipedia article about what was meant ("Uzi (rapçi)"):
                # build the panel from that article, shown from the next search on.
                from urllib.parse import unquote
                from api.wiki import fetch_article, title_matches
                for r in results[:20]:
                    u = r.get("url") or ""
                    if "wikipedia.org/wiki/" in u:
                        art = unquote(u.rsplit("/wiki/", 1)[-1]).replace("_", " ").split("#")[0]
                        lang = (urlparse(u).hostname or "").split(".")[0]
                        if title_matches(fixed or q, art) and ":" not in art:
                            fetch_article(fixed or q, lang, art, opts.get("region"))
                            break
            if kp and corroborated:
                other_names = [c.get("title") for c in kp.get("candidates") or [] if c.get("title")]
                if kp.get("sections") and kp.get("url"):
                    wiki_sections[live.url_key(kp["url"])] = kp["sections"]
                _m = re.match(r"^(.*?)\s*\((.+)\)\s*$", kp.get("base_title") or kp.get("title") or "")
                thread_q = f"{_m.group(1)} {_m.group(2)}" if _m else None
                site = kp.get("website")
                if site and not any(live.url_key(site).split("/")[0] == live.url_key(r["url"]).split("/")[0]
                                    for r in page_items[:3]):
                    # The entity's official site goes first (Wikidata P856), like Google does.
                    page_items = [{"title": kp["title"], "url": site, "snippet": kp.get("subtitle") or (kp.get("extract") or "")[:200],
                                   "sources": ["wikidata"], "score": 0},
                                  *[r for r in page_items if live.url_key(r["url"]) != live.url_key(site)]][:PAGE_SIZE]
                knowledge = {"title": kp["title"], "description": kp.get("extract") or "", "image_url": kp.get("thumbnail"),
                             "url": kp["url"], "facts": kp.get("facts") or {}, "subtitle": kp.get("subtitle"),
                             "lang": kp.get("lang"), "human": bool(kp.get("human")),
                             "profiles": kp.get("profiles") or [], "related": kp.get("related") or [],
                             "related_kind": kp.get("related_kind"), "related_types": kp.get("related_types") or [],
                             "books": await _inline_covers(kp.get("books") or []),
                             "music": bool(kp.get("music")), "listen": kp.get("listen") or [],
                             "songs": kp.get("songs") or [], "events": kp.get("events") or [],
                             "tiles": await _entity_tiles(fixed or q, opts, kp, results)}
                knowledge["images"] = [t["src"] for t in knowledge["tiles"] if t.get("kind") == "photo"]
        except asyncio.TimeoutError:
            print(f"[WEB] knowledge lookup timed out for {q!r}", flush=True)
            knowledge = None
        except Exception as e:
            # Never silently: this block once failed on every search without a trace.
            print(f"[WEB] knowledge block error for {q!r}: {type(e).__name__}: {e}", flush=True)
            knowledge = None
    # Sitelinks under the first result when the query names that site.
    top_links: list[dict] = []
    if page == 1 and page_items:
        from lib import sitelinks
        top = page_items[0]
        if sitelinks.is_navigational(data.get("auto_corrected") or q, top["url"]):
            host = sitelinks.host_of(top["url"])
            nav = await sitelinks.cached(host)
            if not nav:
                sitelinks.schedule(host, top["url"])
            same = [r for r in results[1:30] if sitelinks.host_of(r["url"]) == host]
            seen = {live.url_key(top["url"])}
            for link in [*nav, *same]:
                k = live.url_key(link["url"])
                if k not in seen:
                    seen.add(k)
                    top_links.append({"title": link.get("title") or "", "url": link["url"],
                                      "snippet": (link.get("snippet") or "")[:160]})
                if len(top_links) >= 6:
                    break
            if top_links:
                shown = {live.url_key(l["url"]) for l in top_links}
                page_items = [page_items[0], *[r for r in page_items[1:] if live.url_key(r["url"]) not in shown]]
    # Fetch icons for these hosts now, so the browser's icon requests hit memory.
    favicons.warm([r["url"] for r in page_items])
    spell = data.get("spell")
    took = (time.time() - t_start) * 1000
    paa = (data.get("people_also_ask") or data.get("faq") or []) if page == 1 else []
    if page == 1 and not paa:
        try:
            from api.ai import cached_paa
            paa = await asyncio.wait_for(cached_paa(fixed or q, opts.get("language")), 0.2) or []
        except Exception:
            paa = []
    # Pictures next to the results come inside the response (small, made ahead of time).
    try:
        from lib import thumbs
        pics = [r.get("thumbnail") for r in page_items if r.get("thumbnail")]
        pics += [f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg" for r in page_items
                 for m in [_YT_ID.search(r.get("url") or "")] if m and _VIDEO_PAGE.search(r.get("url") or "")]
        await thumbs.load(pics)
        thumbs.warm(pics, (336, 189))
        # and the next pages', so they are ready before they are opened
        thumbs.warm([r.get("thumbnail") for r in results[start + PAGE_SIZE:start + 3 * PAGE_SIZE] if r.get("thumbnail")], (336, 189))
    except Exception as e:
        print(f"[WEB] thumbs error: {e}", flush=True)
    top_news: list[dict] = []
    if page == 1:
        try:
            top_news = await _top_news(q, opts)
        except Exception as e:
            print(f"[WEB] news block error: {e}", flush=True)
    images_strip, videos_strip, vid_map = ([], [], {})
    try:
        images_strip, videos_strip, vid_map = await _strips(q, results, page_items, opts, bool(knowledge))
        if page != 1:
            images_strip, videos_strip = [], []
    except Exception as e:
        print(f"[WEB] strips error: {e}", flush=True)
    return SearchResponse(
        query=q,
        results=[_to_result(r, top_links if i == 0 else None, vid_map, wiki_sections) for i, r in enumerate(page_items)],
        spellcheck=(SpellcheckData(correction=fixed, originalQuery=q, isAutoCorrected=True) if fixed else
                    SpellcheckData(correction=spell, originalQuery=q, isAutoCorrected=False) if spell else None),
        backend_timings={},
        total_results=max(len(results), len(results) + es_total),
        took_ms=round(took, 2),
        metasearch=True,
        cached=cached,
        related_searches=data.get("related_searches") or [],
        people_also_ask=paa,
        discussions=await _discussions(data, {**opts, "_q": q, "_other_names": other_names,
                                              "_thread_q": thread_q}) if page == 1 else [],
        knowledge_graph=data.get("knowledge_graph"),
        answer_box=data.get("answer_box"),
        has_more=len(results) > start + PAGE_SIZE or es_total > 0,
        knowledge=knowledge,
        featured=feat,
        images_strip=images_strip,
        videos_strip=videos_strip,
        top_news=top_news,
        safety=await _safety(opts, t_start),
    )


async def _entity_images(q: str, region: str | None, kp: dict) -> list[dict]:
    """Photos for the entity block, each with where it comes from: Wikipedia's picture
    and the entity's own Commons photos first, then image-search pictures that are
    about it (their title or page names the entity)."""
    out: list[dict] = []
    if kp.get("thumbnail"):
        out.append({"src": kp["thumbnail"], "source": "Vikipedi" if (kp.get("lang") or "") == "tr" else "Wikipedia"})
    out += [{"src": u, "source": "Wikimedia Commons"} for u in kp.get("photos") or []]
    name_toks = [t for t in live.query_tokens(kp.get("title") or q) if len(t) > 2]
    q_toks = live.query_tokens(q)

    def about(it: dict) -> bool:
        hay = _fold(f"{it.get('alt')} {it.get('page_title')} {it.get('page_url')}").replace(" ", "")
        if q_toks and all(t in hay for t in q_toks):
            return True
        return bool(name_toks) and sum(t in hay for t in name_toks) >= max(1, (len(name_toks) + 1) // 2)

    # A name with several meanings ("Uzi": the rapper / the rifle): the photos come from a
    # search for the panel's own title ("Uzi rapçi"), made in the background if needed.
    m = re.match(r"^(.*?)\s*\((.+)\)\s*$", kp.get("title") or "")
    # (a bracketed word in a Wikipedia title always marks a name with several meanings)
    img_q = f"{m.group(1)} {m.group(2)}" if m else q
    if img_q != q:
        q_toks = live.query_tokens(m.group(1))
        name_toks = q_toks
        entry = await cache.get("img", cache.make_key("img", img_q, (region or "global").lower(), False), timeout=0.2)
        if not entry:
            _schedule_image_search(img_q, region)
    seen = {o["src"] for o in out}
    for safe in (False, True):
        entry = await cache.get("img", cache.make_key("img", img_q, (region or "global").lower(), safe), timeout=0.2)
        for it in (entry or {}).get("data", {}).get("results", [])[:60]:
            w, h = it.get("width") or 0, it.get("height") or 0
            src = it.get("thumbnail") or it.get("url")
            if src and src not in seen and about(it) and (not w or not h or 0.5 <= w / h <= 2.2):
                seen.add(src)
                host = (urlparse(it.get("page_url") or "").hostname or "").removeprefix("www.")
                out.append({"src": src, "source": host or None})
            if len(out) >= 20:
                return out
    return out


_img_jobs: set[str] = set()


def _schedule_image_search(q: str, region: str | None):
    """Image search for a panel's own title, stored for the next search (free engines)."""
    key = f"{q}|{region}"
    if key in _img_jobs:
        return
    _img_jobs.add(key)

    async def run():
        try:
            from lib import media_search

            async def no_rover():
                return []
            await media_search.search("img", q, (region or "global").lower(), False, 1, False, no_rover)
        except Exception as e:
            print(f"[WEB] entity image search error: {e}", flush=True)
        finally:
            _img_jobs.discard(key)

    asyncio.create_task(run())


async def _entity_tiles(q: str, opts: dict, kp: dict, results: list) -> list[dict]:
    """The block's tiles, Google-style: the big photo first (with its source), then the
    entity's own videos and a social post when there are any, then more photos.
    Fewer than 3 photos: no collage (one logo stretched across the page is worse)."""
    photos = [{**p, "kind": "photo"} for p in await _entity_images(q, opts.get("region"), kp)]
    if not photos:
        return []
    name_toks = [t for t in live.query_tokens(kp.get("title") or q) if len(t) > 2]

    def about(text: str) -> bool:
        hay = _fold(text).replace(" ", "")
        return bool(name_toks) and sum(t in hay for t in name_toks) >= max(1, (len(name_toks) + 1) // 2)

    videos = []
    for v in await _media("vid", q, opts, wait=0.4):
        if v.get("thumbnail_url") and about(f"{v.get('title')} {v.get('publisher')}"):
            videos.append({"kind": "video", "src": v["thumbnail_url"], "url": v.get("url"), "title": v.get("title"),
                           "duration": v.get("duration"), "publisher": v.get("publisher"), "date": v.get("date"),
                           "source": "YouTube" if "youtu" in (v.get("url") or "") else None})
        if len(videos) >= 2:
            break
    posts = []
    for r in results[:20]:
        url = r.get("url") or ""
        if r.get("thumbnail") and re.search(r"instagram\.com/(p|reel)/|(x|twitter)\.com/[^/]+/status/", url):
            posts.append({"kind": "post", "src": r["thumbnail"], "url": url, "text": r.get("snippet") or r.get("title"),
                          "date": r.get("date"), "source": "Instagram" if "instagram" in url else "X"})
            break
    ordered = [photos[0], *(videos[:1] + posts + videos[1:2]), *photos[1:]]
    # Only pictures already fetched and shrunk on the server go in: they come inside the
    # response (no grey boxes, nothing loading), and their fingerprints drop copies of
    # the same photo found on other sites. The rest are prepared now (typing a query
    # starts this), for the next search.
    from lib import thumbs
    srcs = [t["src"] for t in ordered]
    await thumbs.load(srcs)
    thumbs.warm(srcs, (560, 360))

    def pick():
        tiles, prints = [], []
        for t in ordered:
            uri, fp = thumbs.data_uri(t["src"]), thumbs.fingerprint(t["src"])
            if not uri or any(thumbs.same_picture(fp, p) for p in prints):
                continue
            prints.append(fp)
            tiles.append({**t, "src": uri, "ar": thumbs.aspect(t["src"])})
            if len(tiles) >= 12:
                break
        return tiles

    tiles = pick()
    if sum(1 for t in tiles if t["kind"] == "photo") < 3:
        # First search for this entity: the pictures are being prepared right now
        # (Commons photos take ~0.5 s). Give them a moment rather than no collage.
        await thumbs.ready(srcs[:14], 0.7)
        tiles = pick()
    photos = [t for t in tiles if t["kind"] == "photo"]
    if len(photos) < 3:
        return []  # fewer than 3 different photos ready: no collage this time
    # The big tile is a landscape (or square) photo: a portrait one would lose its head.
    big = next((t for t in photos if (t.get("ar") or 1.0) >= 0.95), None)
    if big is not None and big is not tiles[0]:
        tiles.remove(big)
        tiles.insert(0, big)
    return tiles


async def _inline_covers(books: list[dict]) -> list[dict]:
    """Book covers inside the response when they are ready (no waiting for Open Library)."""
    from lib import thumbs
    urls = [b.get("cover") for b in books if b.get("cover")]
    await thumbs.load(urls)
    thumbs.warm(urls, (224, 336))
    return [{**b, "cover": thumbs.data_uri(b.get("cover")) or b.get("cover")} for b in books]


# ── Public helpers (used by other routers) ─────────────────────────────────

async def fetch_external_results(query: str, region: str = "global", language: str | None = None) -> list:
    """Cached web results for other features (Roveric, AI). Never spends Brave quota."""
    opts = {"region": region or "global", "language": language, "spell_check": False,
            "key": web_key(query, region or "global")}
    entry = await cache.get(NS, opts["key"])
    if entry and entry.get("quality", 0) > 0:
        return entry["data"]["results"][:20]
    data = await cache.single_flight(opts["key"], lambda: _live(query, query, opts, use_brave=False, prefetch=True))
    return data["results"][:20]


async def save_external_results_to_db(results: list, query: str, engine: str = "metasearch"):
    persist.enqueue(results)


async def prefill(q: str, region: str = "global", language: str | None = None) -> int:
    """Used by the search bot: make sure a default search for `q` is cached. Free sources only."""
    q = q.strip()
    if not q:
        return 0
    opts = {"key": web_key(q, region), "region": (region or "global").lower(), "language": language,
            "spell_check": True, "safe_search": False, "sort": "relevance"}
    entry = await cache.get(NS, opts["key"])
    if entry and entry["quality"] >= GOOD_RESULTS and entry["age"] < _fresh_window(q):
        return 0
    if entry and entry["quality"] >= 1:
        if await cache.claim_refresh(NS, opts["key"], 90):
            await _refresh(q, q, opts, entry["data"])
        return 1
    data = await cache.single_flight(f"{opts['key']}:1", lambda: _live(q, q, opts, use_brave=False, prefetch=True))
    return len(data.get("results", []))


# ── Routes ─────────────────────────────────────────────────────────────────

@router.get("/search", response_model=SearchResponse)
async def search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=500),
    page: int = Query(1, ge=1, le=50),
    date_filter: Optional[str] = Query(None, description="anytime|day|week|month|year|custom"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    mode: Optional[str] = Query(None, description="verbatim|personalized"),
    sort: str = Query("relevance", description="relevance|newest"),
    safe_search: bool = Query(False),
    region: Optional[str] = Query(None),
    language: Optional[str] = Query(None),
    history_urls: Optional[str] = Query(None),
    spell_check: Optional[str] = Query("1"),
    prefetch: int = Query(0, description="1 = typing prefetch: free sources only"),
    r_src: Optional[str] = Query(None), r_ua: Optional[str] = Query(None), r_cli: Optional[str] = Query(None),
    r_sv: Optional[str] = Query(None), r_csrf: Optional[str] = Query(None), r_ei: Optional[str] = Query(None),
    r_sig: Optional[str] = Query(None), r_vid: Optional[str] = Query(None), r_oq: Optional[str] = Query(None),
    r_lp: Optional[str] = Query(None), t_zero: Optional[str] = Query(None),
    lens_sites: Optional[str] = Query(None),
    lens_exclude_sites: Optional[str] = Query(None),
    lens_keywords: Optional[str] = Query(None),
    lens_exclude_keywords: Optional[str] = Query(None),
    lens_file_type: Optional[str] = Query(None),
    lens_region: Optional[str] = Query(None),
):
    t_start = time.time()
    q = q.strip()
    eff_region = (lens_region or region or "global").lower()

    # Developer API: a key is optional on the website, but if one is sent it must be valid.
    raw_key = request.headers.get("x-rover-key") or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if raw_key.startswith("rvr_"):
        from lib import auth
        if not await auth.check_api_key(raw_key):
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="invalid_api_key")

    if not prefetch:
        from api.routers.utils import _log_api_analytics
        client_ip = request.client.host if request.client else "unknown"
        asyncio.create_task(_log_api_analytics(
            endpoint="/api/search", target_url=q, r_src=r_src, r_ua=r_ua, r_cli=r_cli, r_sv=r_sv,
            r_csrf=r_csrf, r_ei=r_ei, r_sig=r_sig, r_vid=r_vid, r_oq=r_oq, r_lp=r_lp, ip=client_ip))
        prewarm(q, language)
    elif len(q) >= 4:
        prewarm(q, language)  # typing: start the knowledge-panel lookup now, it is usually ready at Enter

    extra_filters = []
    def split(v):
        return [s.strip() for s in (v or "").split(",") if s.strip()]
    if split(lens_sites):
        extra_filters.append({"bool": {"should": [{"wildcard": {"domain": f"*{s}*"}} for s in split(lens_sites)],
                                       "minimum_should_match": 1}})
    if split(lens_exclude_sites):
        extra_filters.append({"bool": {"must_not": [{"wildcard": {"domain": f"*{s}*"}} for s in split(lens_exclude_sites)]}})

    key = web_key(q, eff_region, date_filter, from_date, to_date, mode, sort,
                  lens_sites, lens_exclude_sites, lens_keywords, lens_exclude_keywords, lens_file_type)
    if spell_check == "0":
        key += "r"  # "search instead for": its own entry, never overwrites a stored correction
    opts = {
        "key": key, "region": eff_region, "language": language, "date_filter": date_filter,
        "from_date": from_date, "to_date": to_date, "mode": mode, "sort": sort,
        "extra_filters": extra_filters, "boost_urls": split(history_urls),
        "safe_search": safe_search, "spell_check": spell_check != "0",
    }
    meta_q = _meta_query(q, mode, lens_sites, lens_exclude_sites, lens_keywords, lens_exclude_keywords, lens_file_type)
    if not prefetch and page == 1:
        # Safe for an automatic AI summary? A model decides, in parallel with the search.
        from lib import safety
        opts["safety_task"] = asyncio.ensure_future(safety.classify(q))
    if page == 1:
        _start_media(q, eff_region, bool(safe_search))

    entry = await cache.get(NS, key)
    corrected = None
    if entry and entry["data"].get("redirect") and opts["spell_check"]:
        corrected = entry["data"]["redirect"]
        key = web_key(corrected, eff_region)
        opts = {**opts, "key": key}
        q_shown, q = q, corrected
        meta_q = corrected
        entry = await cache.get(NS, key)
    elif entry and entry["data"].get("redirect"):
        entry = None  # "search instead for" the original spelling
    # An entry with no storable results is still a hit while Brave's answer for it is in RAM.
    if entry and (entry.get("quality", 0) >= 1
                  or (not prefetch and entry["data"].get("full") and _brave_mem_get(key))):
        data = entry["data"]
        if corrected:
            data = {**data, "auto_corrected": corrected}
            q = q_shown
        if not prefetch:
            cache.note_hit(NS, key)
        weak = entry["quality"] < GOOD_RESULTS or _relevant(q, data.get("results", [])) < 5
        mem = _brave_mem_get(key)
        if mem:
            data = {**data, "results": live.merge({"braveapi": mem[0], "prev": data.get("results", [])}, query=q),
                    "faq": mem[1]["faq"], "discussions": mem[1]["discussions"]}
            weak = weak and _relevant(q, data["results"]) < 5
        if (entry["age"] > _fresh_window(q) or weak) and await cache.claim_refresh(NS, key, 90):
            asyncio.create_task(_refresh(q, meta_q, opts, data))
        if weak and not prefetch and (entry["enriched_age"] is None or entry["enriched_age"] > ENRICH_EVERY):
            _schedule_enrich(q, meta_q, opts, data)
        if not prefetch:
            _schedule_featured(q, opts, data)
            if page == 1:
                _schedule_threads(q, meta_q, opts)
            if page == 1 and not data.get("people_also_ask"):
                from api.ai import schedule_paa
                asyncio.create_task(schedule_paa(q, data.get("results", []), opts.get("language")))
        if (opts["spell_check"] and not corrected and meta_q == q and not data.get("no_fix")
                and opts["key"] not in _fixing and _relevant(q, data.get("results", [])) < 3):
            _fixing.add(opts["key"])
            asyncio.create_task(_fix_cached(q, opts, data))
        # A list only the typing prefetch built (free engines, no Brave) is never the
        # final answer: a real search asks Brave once and replaces it.
        # A weak entry from a real search is not searched again (that would repeat paid
        # calls on every visit): the SerpAPI enrichment above upgrades it in the background.
        prefetch_only = not data.get("full") and not mem
        if prefetch or page > 1 or not prefetch_only:
            return await _respond(q, data, page, opts, t_start, cached=True)

    # Miss (or a list only the prefetch built): go live. Brave only for real searches.
    data = await cache.single_flight(
        f"{key}:{int(bool(prefetch))}",
        lambda: _live_checked(q, meta_q, opts, use_brave=not prefetch, prefetch=bool(prefetch)))
    if corrected:
        data = {**data, "auto_corrected": corrected}
        q = q_shown
    return await _respond(q, data, page, opts, t_start, cached=False)


@router.get("/search/spellcheck", response_model=SpellCheckResponse)
async def get_spellcheck(q: str = Query(..., min_length=1), r_lp: Optional[str] = Query("tr")):
    correction = await spell_checker.check(q, r_lp or "tr")
    return SpellCheckResponse(original_query=q, correction=correction)


@router.get("/search/status")
async def search_status():
    """Engine health and paid API usage (no secrets)."""
    return {"engines": live.health.snapshot(), "quota": await quota.status()}
