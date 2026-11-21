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
from metasearch.engines import braveapi, serpapi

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
                early_stored = live.merge(live.storable(sources, q), query=q)
                if early_stored and len(early_stored) >= len(data["results"]) and not await _redirected(opts["key"]):
                    upd = {**data, **{k: v for k, v in (serp_extra or {}).items() if v}, "results": early_stored}
                    await cache.put(NS, opts["key"], q, upd, quality=len(early_stored))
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
        stored = live.merge(live.storable(all_sources, q), query=q)
        spell = data.get("spell")
        if spell is None and spell_task.done() and not spell_task.cancelled():
            spell = spell_task.result()
        if serp_extra:  # Google's PAA / related searches arrived after the response
            data = {**data, **{k: v for k, v in serp_extra.items() if v}}
        if stored and len(stored) >= len(data["results"]):
            new = {**data, "results": stored, "spell": spell}
            if not await _redirected(opts["key"]):
                await cache.put(NS, opts["key"], q, new, quality=len(stored))
            persist.enqueue(stored)
            data = new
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
        fresh = live.storable(sources, q)
        if not fresh:
            return
        prev = [r for r in old.get("results", []) if not set(r.get("sources") or []) <= live.NON_STORABLE]
        fresh["prev"] = prev
        stored = live.merge(fresh, query=q)
        await cache.put(NS, opts["key"], q, {**old, "results": stored}, quality=len(stored))
        persist.enqueue(stored)
        print(f"[WEB] refreshed q={q!r} {len(prev)}->{len(stored)}", flush=True)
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
        latest = await cache.get(NS, opts["key"])
        base = latest["data"] if latest else data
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
        base = (latest or {}).get("data") or data
        # Brave-only results (kept in memory) must not end up in the stored entry.
        prev = [r for r in base.get("results", []) if not set(r.get("sources") or ["?"]) <= live.NON_STORABLE]
        stored = live.merge(live.storable({"google": g["results"], "prev": prev}, q), query=q)
        new = {**base, "results": stored,
               "people_also_ask": g["people_also_ask"] or base.get("people_also_ask") or [],
               "related_searches": g["related_searches"] or base.get("related_searches") or [],
               "knowledge_graph": g["knowledge_graph"] or base.get("knowledge_graph"),
               "answer_box": g["answer_box"] or base.get("answer_box")}
        from lib import featured as _featured
        fb = _featured.from_answer_box(new["answer_box"])
        if fb:
            new["featured"] = fb
        await cache.put(NS, opts["key"], q, new, quality=len(stored), enriched=True)
        persist.enqueue(stored)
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


# ── Response building ──────────────────────────────────────────────────────

def _to_result(r: dict, links: list | None = None) -> SearchResult:
    return SearchResult(title=r["title"], url=r["url"], snippet=r.get("snippet") or "",
                        score=float(r.get("score") or 0), sources=r.get("sources") or [], date=r.get("date"),
                        sitelinks=links or [], favicon=favicons.data_uri(r["url"]))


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
    feat = None
    if page == 1:
        feat = data.get("featured") or None
        try:
            from api.wiki import cached_summary
            kp = await asyncio.wait_for(cached_summary(fixed or q), 0.4)
            # Only when the web agrees: a Wikipedia page must be among the top results.
            corroborated = False
            if kp:
                hosts = {live.url_key(r.get("url") or "").split("/")[0] for r in results[:10]}
                site_host = live.url_key(kp.get("website") or "").split("/")[0]
                # Shown only when the web agrees it's about this entity: its Wikipedia page or
                # its official site is in the top results, or its name is exactly the query.
                corroborated = (any("wikipedia.org/" in (r.get("url") or "") for r in results[:10])
                                or (site_host and site_host in hosts)
                                or _fold(kp.get("title", "")).strip() == _fold(fixed or q).strip())
                if not corroborated:
                    print(f"[WEB] knowledge for {q!r} skipped: not corroborated by the results", flush=True)
            if kp and corroborated:
                site = kp.get("website")
                if site and not any(live.url_key(site).split("/")[0] == live.url_key(r["url"]).split("/")[0]
                                    for r in page_items[:3]):
                    # The entity's official site goes first (Wikidata P856), like Google does.
                    page_items = [{"title": kp["title"], "url": site, "snippet": kp.get("subtitle") or (kp.get("extract") or "")[:200],
                                   "sources": ["wikidata"], "score": 0},
                                  *[r for r in page_items if live.url_key(r["url"]) != live.url_key(site)]][:PAGE_SIZE]
                knowledge = {"title": kp["title"], "description": kp.get("extract") or "", "image_url": kp.get("thumbnail"),
                             "url": kp["url"], "facts": kp.get("facts") or {}, "subtitle": kp.get("subtitle"),
                             "lang": kp.get("lang"), "images": await _entity_images(fixed or q, opts.get("region"), kp.get("thumbnail"))}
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
    return SearchResponse(
        query=q,
        results=[_to_result(r, top_links if i == 0 else None) for i, r in enumerate(page_items)],
        spellcheck=(SpellcheckData(correction=fixed, originalQuery=q, isAutoCorrected=True) if fixed else
                    SpellcheckData(correction=spell, originalQuery=q, isAutoCorrected=False) if spell else None),
        backend_timings={},
        total_results=max(len(results), len(results) + es_total),
        took_ms=round(took, 2),
        metasearch=True,
        cached=cached,
        related_searches=data.get("related_searches") or [],
        people_also_ask=paa,
        discussions=data.get("discussions") or [],
        knowledge_graph=data.get("knowledge_graph"),
        answer_box=data.get("answer_box"),
        has_more=len(results) > start + PAGE_SIZE or es_total > 0,
        knowledge=knowledge,
        featured=feat,
    )


async def _entity_images(q: str, region: str | None, main: str | None) -> list[str]:
    """Up to 5 picture URLs for the entity block, from the cached image search
    (chosen on the server so the collage is identical on every paint)."""
    out: list[str] = [main] if main else []
    for safe in (False, True):
        entry = await cache.get("img", cache.make_key("img", q, (region or "global").lower(), safe), timeout=0.2)
        for it in (entry or {}).get("data", {}).get("results", [])[:12]:
            w, h = it.get("width") or 0, it.get("height") or 0
            src = it.get("thumbnail") or it.get("url")
            if src and src not in out and (not w or not h or 0.5 <= w / h <= 2.2):
                out.append(src)
            if len(out) >= 8:  # 5 shown, the rest are spares for pictures that fail to load
                return out
    return out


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
        prewarm(q)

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
