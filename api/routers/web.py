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
import asyncio
from datetime import datetime
import hashlib
from lib.search_logger import slog

router = APIRouter()

# Rover positions (5, 11, 14, 15)
ROVER_POSITIONS = {5, 11, 14, 15}

# Singleton MetaSearch instance — created once, sessions stay warm
from metasearch.metasearch import MetaSearch
_meta_search = MetaSearch()

async def fetch_external_results(query: str) -> list:
    """Fetch results from metasearch using in-process singleton (no subprocess)"""
    slog(f"  [FETCH_EXTERNAL] start query=\"{query}\"")
    try:
        slog(f"  [FETCH_EXTERNAL] calling _meta_search.search via to_thread")
        raw = await asyncio.to_thread(_meta_search.search, query)
        slog(f"  [FETCH_EXTERNAL] raw_results={len(raw)}")
        results = [
            {
                'title': r.get('title', ''),
                'url': r.get('url', ''),
                'snippet': (r.get('snippet', '') or '')[:300],
                'source': r.get('source', 'unknown'),
            }
            for r in raw
        ]
        slog(f"  [FETCH_EXTERNAL] parsed_results={len(results)}")
        return results
    except Exception as e:
        slog(f"  [FETCH_EXTERNAL] ERROR: {type(e).__name__}: {e}")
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
    slog(f"  [MERGE] start rover={len(rover_results)} external={len(external_results)} ROVER_POSITIONS={ROVER_POSITIONS}")
    merged = []
    rover_idx = 0
    external_idx = 0
    
    for position in range(1, 21):
        if position in ROVER_POSITIONS and rover_idx < len(rover_results):
            merged.append(rover_results[rover_idx])
            slog(f"  [MERGE] pos={position} -> ROVER[{rover_idx}] title=\"{rover_results[rover_idx].title[:40]}\"")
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
            slog(f"  [MERGE] pos={position} -> EXTERNAL[{external_idx}] source={ext.get('source','?')} title=\"{ext.get('title','')[:40]}\"")
            external_idx += 1
        elif rover_idx < len(rover_results):
            merged.append(rover_results[rover_idx])
            slog(f"  [MERGE] pos={position} -> ROVER[{rover_idx}] (fallback) title=\"{rover_results[rover_idx].title[:40]}\"")
            rover_idx += 1
        else:
            slog(f"  [MERGE] pos={position} -> EMPTY (no more results)")
    
    slog(f"  [MERGE] end total={len(merged)} rover_used={rover_idx} external_used={external_idx}")
    return merged

@router.get("/search", response_model=SearchResponse)
async def search(
    request: Request,
    background_tasks: BackgroundTasks,
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    date_filter: Optional[str] = Query(None, description="anytime|day|week|month|year"),
    sort: Optional[str] = Query(None, description="relevance|newest"),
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
):
    start_time = time.time()
    backend_timings = {}
    
    t_zero_f = float(t_zero) / 1000.0 if t_zero else start_time
    
    last_t = start_time
    
    backend_timings["bk_queue_network_wait"] = f"[{(start_time - t_zero_f):.3f}s] (Pre-route wait)"
    
    slog(f"----------search-----------")
    slog(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')}] query=\"{q}\" page={page} safe_search={safe_search} date_filter={date_filter} sort={sort} region={region} language={language} spell_check={spell_check}")
    slog(f"[{(start_time - t_zero_f):.3f}s] bk_queue_network_wait (Pre-route wait)")
    
    def log_t(name: str):
        nonlocal last_t
        now = time.time()
        backend_timings[name] = f"[{(last_t - t_zero_f):.3f}s - {(now - t_zero_f):.3f}s]"
        last_t = now

    try:
        from api.models import SpellcheckData
        
        original_q = q
        is_auto_corrected = False
        correction = None
        
        log_t("bk_init")
        slog(f"[+{time.time()-start_time:.4f}s] bk_init done")
        spellcheck_data = None
        if spell_check == "1":
            slog(f"[+{time.time()-start_time:.4f}s] spellcheck_start lang={language or r_lp or 'tr'}")
            try:
                correction = await asyncio.wait_for(spell_checker.check(q, language or r_lp or "tr"), timeout=0.18)
                slog(f"[+{time.time()-start_time:.4f}s] spellcheck_end correction={correction}")
            except asyncio.TimeoutError:
                slog(f"[+{time.time()-start_time:.4f}s] spellcheck_TIMEOUT (0.18s)")
                print("[SPELLCHECK] Timeout reached (0.18s), skipping spellcheck to prevent latency.", flush=True)
            except Exception as e:
                slog(f"[+{time.time()-start_time:.4f}s] spellcheck_ERROR: {e}")
                print(f"[SPELLCHECK] Error: {e}", flush=True)
        else:
            slog(f"[+{time.time()-start_time:.4f}s] spellcheck_skipped")

        log_t("bk_spellcheck")
        slog(f"[+{time.time()-start_time:.4f}s] bk_spellcheck done")

        if correction and correction.lower() != original_q.lower():
            spellcheck_data = SpellcheckData(
                correction=correction,
                originalQuery=original_q,
                isAutoCorrected=is_auto_corrected
            )

        from api.routers.utils import _log_api_analytics
        
        client_ip = request.client.host if request.client else "unknown"
        asyncio.create_task(_log_api_analytics(
            endpoint="/api/search",
            target_url=q,
            r_src=r_src,
            r_ua=r_ua,
            r_cli=r_cli,
            r_sv=r_sv,
            r_csrf=r_csrf,
            r_ei=r_ei,
            r_sig=r_sig,
            r_vid=r_vid,
            r_oq=r_oq,
            r_lp=r_lp,
            ip=client_ip
        ))
        slog(f"[+{time.time()-start_time:.4f}s] analytics_task_created")

        prewarm(q)
        slog(f"[+{time.time()-start_time:.4f}s] prewarm done")

        offset = (page - 1) * 20
        slog(f"[+{time.time()-start_time:.4f}s] offset={offset}")
        
        extra_filters = []
        if safe_search:
            extra_filters.append({
                "bool": {
                    "must_not": [
                        {"terms": {"domain": ADULT_DOMAINS}},
                    ]
                }
            })

        boost_urls = []
        
        if history_urls:
            boost_urls.extend([u.strip() for u in history_urls.split(",") if u.strip()])
            
        log_t("bk_setup_filters")
        slog(f"[+{time.time()-start_time:.4f}s] bk_setup_filters done safe_search={safe_search} history_urls={len(boost_urls)}")

        slog(f"[+{time.time()-start_time:.4f}s] db_boost_start")
        try:
            from lib.db import Database
            pool = await Database.get_pool()
            slog(f"[+{time.time()-start_time:.4f}s] db_pool_acquired")
            async with pool.acquire() as connection:
                slog(f"[+{time.time()-start_time:.4f}s] db_connection_acquired")
                rows = await connection.fetch('''
                    SELECT url FROM click_logs
                    WHERE query=$1
                    GROUP BY url
                    ORDER BY count(*) DESC
                    LIMIT 5
                ''', q.lower().strip())
                for row in rows:
                    boost_urls.append(row["url"])
            slog(f"[+{time.time()-start_time:.4f}s] db_boost_end boost_urls={len(boost_urls)}")
        except Exception as e:
            slog(f"[+{time.time()-start_time:.4f}s] db_boost_ERROR: {e}")
            print(f"[TRACK] Error fetching collective learning trends: {e}")
            
        log_t("bk_db_boost")
        slog(f"[+{time.time()-start_time:.4f}s] bk_db_boost done")

        # Parallel search: Rover DB + Metasearch
        async def timed_rover():
            t0 = time.time()
            slog(f"[+{t0-start_time:.4f}s] rover_es_start")
            res = await search_pages(
                query=q,
                offset=offset,
                size=20,
                date_filter=date_filter,
                sort_by=sort if sort and sort != "relevance" else None,
                extra_filters=extra_filters if extra_filters else None,
                region=region,
                language=language,
                boost_urls=list(set(boost_urls)) if boost_urls else None,
            )
            t1 = time.time()
            slog(f"[+{t1-start_time:.4f}s] rover_es_end elapsed={t1-t0:.4f}s hits={len(res['hits'])} total={res['total']}")
            backend_timings["bk_rover_es"] = f"[{(t0 - t_zero_f):.3f}s - {(t1 - t_zero_f):.3f}s]"
            return res
            
        async def timed_external():
            t0 = time.time()
            slog(f"[+{t0-start_time:.4f}s] metasearch_start")
            res = await fetch_external_results(q)
            t1 = time.time()
            slog(f"[+{t1-start_time:.4f}s] metasearch_end elapsed={t1-t0:.4f}s results={len(res)}")
            backend_timings["bk_metasearch"] = f"[{(t0 - t_zero_f):.3f}s - {(t1 - t_zero_f):.3f}s]"
            return res
        
        slog(f"[+{time.time()-start_time:.4f}s] gather_start (rover_es + metasearch parallel)")
        rover_result, external_results = await asyncio.gather(timed_rover(), timed_external())
        slog(f"[+{time.time()-start_time:.4f}s] gather_end rover_hits={len(rover_result['hits'])} external={len(external_results)}")
        
        log_t("bk_gather_total_wait")

        rover_results = [
            SearchResult(
                title=hit["title"] or "No Title",
                url=hit["url"],
                snippet=(hit["snippet"] or "")[:300],
                score=hit["score"] or 0.0,
                favicon_url=ensure_favicon(hit),
            )
            for hit in rover_result["hits"]
        ]
        
        log_t("bk_parse_results")
        slog(f"[+{time.time()-start_time:.4f}s] bk_parse_results done rover_results={len(rover_results)}")

        # Merge results
        print(f"[EXTERNAL] Merging results: {len(rover_results)} Rover + {len(external_results)} Metasearch", flush=True)
        merged_results = merge_results(rover_results, external_results)
        
        log_t("bk_merge")
        slog(f"[+{time.time()-start_time:.4f}s] bk_merge done total={len(merged_results)}")
        print(f"[EXTERNAL] Merged total: {len(merged_results)} results", flush=True)

        # Background: Save metasearch results to DB
        if external_results:
            background_tasks.add_task(save_external_results_to_db, external_results, q, "metasearch")
            
        log_t("bk_bg_tasks")

        took = (time.time() - start_time) * 1000
        now = time.time()
        backend_timings["bk_response_build"] = f"[{(last_t - t_zero_f):.3f}s - {(now - t_zero_f):.3f}s]"
        
        slog(f"[+{time.time()-start_time:.4f}s] response_build total_took={time.time()-start_time:.4f}s results={len(merged_results[:20])} took_ms={round(took,2)}")
        slog(f"--- BACKEND TIMINGS (frontend'deki ile aynı) ---")
        for k, v in backend_timings.items():
            slog(f"  {k}: {v}")
        slog(f"  total_results: {rover_result['total'] + len(external_results)}")
        slog(f"  took_ms: {round(took, 2)}")
        slog(f"  backend_total: {time.time()-start_time:.4f}s")
        slog(f"------------------------")
        slog(f"")
        
        return SearchResponse(
            query=q,
            results=merged_results[:20],
            knowledge_panel=None,
            spellcheck=spellcheck_data,
            backend_timings=backend_timings,
            total_results=rover_result["total"] + len(external_results),
            took_ms=round(took, 2),
        )
    except Exception as e:
        slog(f"[+{time.time()-start_time:.4f}s] FATAL_ERROR: {type(e).__name__}: {e}")
        slog(f"------------------------")
        slog(f"")
        raise

@router.get("/search/spellcheck", response_model=SpellCheckResponse)
async def get_spellcheck(
    q: str = Query(..., min_length=1),
    r_lp: Optional[str] = Query("tr")
):
    print(f"[API] Spellcheck requested for q='{q}', lang='{r_lp}'", flush=True)
    correction = await spell_checker.check(q, r_lp or "tr")
    print(f"[API] Spellcheck result for q='{q}': correction='{correction}'", flush=True)
    return SpellCheckResponse(original_query=q, correction=correction)

