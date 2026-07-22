import time
import json
from fastapi import APIRouter, Query, Request, BackgroundTasks
from typing import Optional
from lib.search_engine import search_pages
from lib.favicon import ensure_favicon
from api.models import SearchResponse, SearchResult, SpellCheckResponse
from api.spellcheck import spell_checker
from api.wiki import prewarm
from lib.constants import ADULT_DOMAINS
from lib.search_cache import (
    _build_cache_key, get_cached, set_cached,
    should_refresh, mark_refreshing, mark_refreshed,
    _pending_refresh
)
import asyncio
from datetime import datetime
import hashlib

router = APIRouter()

# Rover positions (5, 11, 14, 15)
ROVER_POSITIONS = {5, 11, 14, 15}

# Singleton MetaSearch instance — created once, sessions stay warm
from metasearch.metasearch import MetaSearch
_meta_search = MetaSearch()

async def fetch_external_results(query: str, region: str = "global") -> list:
    """Fetch results from metasearch using in-process singleton (no subprocess)"""
    try:
        raw = await asyncio.to_thread(_meta_search.search, query, False, region)
        results = [
            {
                'title': r.get('title', ''),
                'url': r.get('url', ''),
                'snippet': (r.get('snippet', '') or '')[:300],
                'source': r.get('source', 'unknown'),
            }
            for r in raw
        ]
        return results
    except Exception as e:
        print(f"[EXTERNAL] Error: {e}", flush=True)
        return []

async def save_external_results_to_db(results: list, query: str, engine: str = "metasearch"):
    """Save metasearch results to DB (background task)"""
    if not results:
        return
    
    try:
        from lib.db import get_db_connection
        from lib.search_engine import bulk_index_pages
        from indexer.db_indexer import DBIndexer
        
        indexer = DBIndexer()
        pages_to_index = []
        
        async with get_db_connection() as conn:
            for result in results:
                url = result.get('url', '')
                title = result.get('title', '')
                snippet = result.get('snippet', '')
                source = result.get('source', 'unknown')
                
                if not url or not title:
                    continue
                
                content_hash = hashlib.md5(snippet.encode()).hexdigest()
                
                try:
                    page_id = await conn.fetchval("""
                        INSERT INTO pages (url, title, description, content, content_hash, http_status, crawled_at, other_engine)
                        VALUES ($1, $2, $3, $4, $5, 200, NOW(), $6)
                        ON CONFLICT (url) DO UPDATE 
                        SET title = EXCLUDED.title,
                            description = EXCLUDED.description,
                            crawled_at = NOW(),
                            other_engine = COALESCE(pages.other_engine, EXCLUDED.other_engine)
                        RETURNING id
                    """, url, title, snippet, snippet, content_hash, source)
                    
                    if page_id:
                        pages_to_index.append({
                            "page_id": page_id,
                            "url": url,
                            "title": title,
                            "description": snippet,
                            "content": snippet,
                            "crawled_at": datetime.now(),
                            "http_status": 200,
                            "price": None,
                            "other_engine": source,
                        })
                except Exception as e:
                    print(f"[EXTERNAL] Error saving {url}: {e}")
                    continue
        
        if pages_to_index:
            await bulk_index_pages(pages_to_index)
            print(f"[EXTERNAL] Indexed {len(pages_to_index)} pages to ES")
            
            async with get_db_connection() as conn:
                for page_data in pages_to_index:
                    try:
                        await indexer.index_page(
                            conn,
                            page_data["page_id"],
                            page_data["url"],
                            page_data["title"],
                            page_data["description"],
                            page_data["content"],
                            page_data["crawled_at"],
                            page_data["price"]
                        )
                    except Exception as e:
                        print(f"[EXTERNAL] Indexer error for {page_data['url']}: {e}")
        
        print(f"[EXTERNAL] Saved {len(pages_to_index)} metasearch results to DB")
    except Exception as e:
        print(f"[EXTERNAL] Error in save_external_results_to_db: {e}")

def merge_results(rover_results: list, external_results: list) -> list:
    """Merge Rover and metasearch results"""
    merged = []
    rover_idx = 0
    external_idx = 0
    
    for position in range(1, 21):
        if position in ROVER_POSITIONS and rover_idx < len(rover_results):
            merged.append(rover_results[rover_idx])
            rover_idx += 1
        elif external_idx < len(external_results):
            ext = external_results[external_idx]
            merged.append(SearchResult(
                title=ext.get('title', 'No Title'),
                url=ext.get('url', ''),
                snippet=ext.get('snippet', ''),
                score=0.0,
                favicon_url=None,
            ))
            external_idx += 1
        elif rover_idx < len(rover_results):
            merged.append(rover_results[rover_idx])
            rover_idx += 1
        else:
            pass
    
    return merged

async def _execute_search(
    q: str, page: int, date_filter: Optional[str], from_date: Optional[str],
    to_date: Optional[str], mode: Optional[str], sort: str, safe_search: bool,
    region: Optional[str], language: Optional[str], history_urls: Optional[str],
    spell_check: Optional[str], eff_region: Optional[str],
    lens_sites: Optional[str], lens_exclude_sites: Optional[str],
    lens_keywords: Optional[str], lens_exclude_keywords: Optional[str],
    lens_file_type: Optional[str], boost_urls: list, extra_filters: list,
    offset: int, zero_f: float,
) -> SearchResponse:
    from api.models import SpellcheckData

    backend_timings = {}
    last_t = time.time()

    def log_t(name: str):
        nonlocal last_t
        now = time.time()
        backend_timings[name] = f"[{(last_t - zero_f):.3f}s - {(now - zero_f):.3f}s]"
        last_t = now

    original_q = q
    is_auto_corrected = False
    log_t("bk_init")

    async def do_spellcheck():
        if spell_check != "1":
            return None
        try:
            return await asyncio.wait_for(spell_checker.check(q, language or "tr"), timeout=0.18)
        except (asyncio.TimeoutError, Exception):
            return None

    async def do_db_boost():
        try:
            async def fetch_db():
                from lib.db import Database
                pool = await Database.get_pool()
                async with pool.acquire() as connection:
                    rows = await connection.fetch('''
                        SELECT url FROM click_logs
                        WHERE query=$1
                        GROUP BY url
                        ORDER BY count(*) DESC
                        LIMIT 5
                    ''', q.lower().strip())
                    return [row["url"] for row in rows]
            return await asyncio.wait_for(fetch_db(), timeout=0.15)
        except (asyncio.TimeoutError, Exception):
            return []

    async def do_es_search(extra_boost_urls: list):
        t0 = time.time()
        all_boost = list(set(boost_urls + extra_boost_urls)) if (boost_urls or extra_boost_urls) else None
        res = await search_pages(
            query=q, offset=offset, size=20,
            date_filter=date_filter, from_date=from_date, to_date=to_date,
            mode=mode, sort_by=sort if sort and sort != "relevance" else None,
            extra_filters=extra_filters if extra_filters else None,
            region=eff_region, language=language, boost_urls=all_boost,
        )
        t1 = time.time()
        backend_timings["bk_rover_es"] = f"[{(t0 - zero_f):.3f}s - {(t1 - zero_f):.3f}s]"
        return res

    correction, db_boost_urls = await asyncio.gather(do_spellcheck(), do_db_boost())
    log_t("bk_spellcheck_and_dbboost")

    async def get_meta():
        if page == 1:
            try:
                meta_q = f'"{q}"' if mode == "verbatim" and not (q.startswith('"') and q.endswith('"')) else q
                if lens_sites:
                    sites_list = [s.strip() for s in lens_sites.split(",") if s.strip()]
                    if sites_list:
                        meta_q += " " + " OR ".join([f"site:{s}" for s in sites_list])
                if lens_exclude_sites:
                    ex_sites_list = [s.strip() for s in lens_exclude_sites.split(",") if s.strip()]
                    if ex_sites_list:
                        meta_q += " " + " ".join([f"-site:{s}" for s in ex_sites_list])
                if lens_keywords:
                    meta_q += " " + " ".join([f'"{k.strip()}"' for k in lens_keywords.split(",") if k.strip()])
                if lens_exclude_keywords:
                    meta_q += " " + " ".join([f'-"{k.strip()}"' for k in lens_exclude_keywords.split(",") if k.strip()])
                if lens_file_type and lens_file_type.lower() not in ["", "any"]:
                    meta_q += f" filetype:{lens_file_type.lower()}"
                res = await fetch_external_results(meta_q, eff_region)
                if res:
                    asyncio.create_task(save_external_results_to_db(res, q, "metasearch"))
                return res
            except Exception:
                pass
        return []

    rover_result, meta_results = await asyncio.gather(
        do_es_search(db_boost_urls), get_meta()
    )
    log_t("bk_es_and_meta_search")

    spellcheck_data = None
    if correction and correction.lower() != original_q.lower():
        spellcheck_data = SpellcheckData(
            correction=correction, originalQuery=original_q, isAutoCorrected=is_auto_corrected
        )

    def normalize_url(url: str) -> str:
        try:
            from urllib.parse import urlparse
            p = urlparse(url)
            host = p.hostname or ""
            host = host.removeprefix("www.").removeprefix("m.")
            return host + p.path.rstrip("/") + p.query
        except Exception:
            return url.rstrip("/")

    seen_urls = set()
    final_results = []
    for r in meta_results:
        url = r.get("url", "")
        key = normalize_url(url)
        if url and key not in seen_urls:
            final_results.append(SearchResult(
                title=r.get("title") or "No Title", url=url,
                snippet=r.get("snippet", ""), score=100.0, favicon_url="",
            ))
            seen_urls.add(key)
    for hit in rover_result["hits"]:
        url = hit.get("url", "")
        key = normalize_url(url)
        if url and key not in seen_urls:
            final_results.append(SearchResult(
                title=hit.get("title") or "No Title", url=url,
                snippet=(hit.get("snippet") or "")[:300],
                score=hit.get("score") or 0.0, favicon_url=ensure_favicon(hit),
            ))
            seen_urls.add(key)

    log_t("bk_parse_results")
    took = (time.time() - zero_f) * 1000
    print(f"[HOTCACHE] p={page} meta={len(meta_results)} es={len(rover_result['hits'])} total={len(final_results)}", flush=True)

    return SearchResponse(
        query=q, results=final_results[:20], knowledge_panel=None,
        spellcheck=spellcheck_data, backend_timings=backend_timings,
        total_results=rover_result.get('total', 0) + len(meta_results),
        took_ms=round(took, 2),
    )


@router.get("/search", response_model=SearchResponse)
async def search(
    request: Request,
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None, description="anytime|day|week|month|year|custom"),
    from_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    to_date: Optional[str] = Query(None, description="YYYY-MM-DD"),
    mode: Optional[str] = Query(None, description="verbatim|personalized"),
    sort: str = Query("relevance", description="relevance|newest"),
    safe_search: bool = Query(True, description="Filter explicit content"),
    region: Optional[str] = Query(None, description="Country code (e.g., tr, us, global)"),
    language: Optional[str] = Query(None, description="Language code (e.g., tr, en)"),
    history_urls: Optional[str] = Query(None, description="Comma-separated URLs from local history"),
    spell_check: Optional[str] = Query("1"),
    r_src: Optional[str] = Query(None),
    r_ua: Optional[str] = Query(None),
    r_cli: Optional[str] = Query(None),
    r_sv: Optional[str] = Query(None),
    r_csrf: Optional[str] = Query(None),
    r_ei: Optional[str] = Query(None),
    r_sig: Optional[str] = Query(None),
    r_vid: Optional[str] = Query(None),
    r_oq: Optional[str] = Query(None),
    r_lp: Optional[str] = Query(None),
    t_zero: Optional[str] = Query(None),
    lens_sites: Optional[str] = Query(None),
    lens_exclude_sites: Optional[str] = Query(None),
    lens_keywords: Optional[str] = Query(None),
    lens_exclude_keywords: Optional[str] = Query(None),
    lens_file_type: Optional[str] = Query(None),
    lens_region: Optional[str] = Query(None),
):
    start_time = time.time()
    t_zero_f = float(t_zero) / 1000.0 if t_zero else start_time

    from api.routers.utils import _log_api_analytics
    client_ip = request.client.host if request.client else "unknown"
    asyncio.create_task(_log_api_analytics(
        endpoint="/api/search", target_url=q,
        r_src=r_src, r_ua=r_ua, r_cli=r_cli, r_sv=r_sv, r_csrf=r_csrf,
        r_ei=r_ei, r_sig=r_sig, r_vid=r_vid, r_oq=r_oq, r_lp=r_lp, ip=client_ip
    ))

    prewarm(q)

    offset = (page - 1) * 20
    extra_filters = []
    if safe_search:
        extra_filters.append({
            "bool": {"must_not": [{"terms": {"domain": ADULT_DOMAINS}}]}
        })
    if lens_sites:
        sites_list = [s.strip() for s in lens_sites.split(",") if s.strip()]
        if sites_list:
            extra_filters.append({
                "bool": {"should": [{"wildcard": {"domain": f"*{s}*"}} for s in sites_list], "minimum_should_match": 1}
            })
    if lens_exclude_sites:
        ex_sites_list = [s.strip() for s in lens_exclude_sites.split(",") if s.strip()]
        if ex_sites_list:
            extra_filters.append({
                "bool": {"must_not": [{"wildcard": {"domain": f"*{s}*"}} for s in ex_sites_list]}
            })

    eff_region = lens_region if lens_region else region
    boost_urls = []
    if history_urls:
        boost_urls.extend([u.strip() for u in history_urls.split(",") if u.strip()])

    cache_key = _build_cache_key(
        q, page, date_filter or "", from_date or "", to_date or "",
        mode or "", sort, region or "", language or "",
        lens_sites or "", lens_exclude_sites or "", lens_keywords or "",
        lens_exclude_keywords or "", lens_file_type or "", lens_region or ""
    )

    cached = await get_cached(cache_key)
    if cached is not None:
        if not should_refresh(cache_key):
            return SearchResponse(**cached)
        if should_refresh(cache_key) and cache_key not in _pending_refresh:
            mark_refreshing(cache_key)
            async def _bg_refresh():
                try:
                    result = await _execute_search(
                        q, page, date_filter, from_date, to_date, mode, sort,
                        safe_search, region, language, history_urls, spell_check,
                        eff_region, lens_sites, lens_exclude_sites, lens_keywords,
                        lens_exclude_keywords, lens_file_type, boost_urls,
                        extra_filters, offset, t_zero_f,
                    )
                    new_results = list(result.results)
                    old_results = cached.get("results", [])
                    new_count = len(new_results)
                    old_count = len(old_results)

                    if new_count > 0 and new_count < 20 and old_count > new_count:
                        old_urls = {r["url"] for r in new_results}
                        for r in old_results:
                            if len(new_results) >= 20:
                                break
                            if r.get("url") not in old_urls:
                                new_results.append(r)
                                old_urls.add(r["url"])
                        result.results = new_results
                        print(f"[HOTCACHE] merged {old_count}+{new_count}->{len(new_results)}", flush=True)
                    elif new_count > 0:
                        pass

                    if new_count > 0:
                        await set_cached(cache_key, result.model_dump())
                        print(f"[HOTCACHE] updated {old_count}->{len(result.results)}", flush=True)
                    else:
                        print(f"[HOTCACHE] skipped, kept {old_count}", flush=True)
                except Exception as e:
                    print(f"[HOTCACHE] Background refresh error: {e}", flush=True)
                finally:
                    mark_refreshed(cache_key)
            asyncio.create_task(_bg_refresh())
            return SearchResponse(**cached)

    result = await _execute_search(
        q, page, date_filter, from_date, to_date, mode, sort,
        safe_search, region, language, history_urls, spell_check,
        eff_region, lens_sites, lens_exclude_sites, lens_keywords,
        lens_exclude_keywords, lens_file_type, boost_urls,
        extra_filters, offset, t_zero_f,
    )

    await set_cached(cache_key, result.model_dump())
    return result

@router.get("/search/spellcheck", response_model=SpellCheckResponse)
async def get_spellcheck(
    q: str = Query(..., min_length=1),
    r_lp: Optional[str] = Query("tr")
):
    print(f"[API] Spellcheck requested for q='{q}', lang='{r_lp}'", flush=True)
    correction = await spell_checker.check(q, r_lp or "tr")
    print(f"[API] Spellcheck result for q='{q}': correction='{correction}'", flush=True)
    return SpellCheckResponse(original_query=q, correction=correction)

