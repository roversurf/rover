import time
import subprocess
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

router = APIRouter()

# Rover positions (5, 11, 14, 15)
ROVER_POSITIONS = {5, 11, 14, 15}

async def fetch_external_results(query: str) -> list:
    """Fetch results from metasearch system in parallel"""
    import time
    start_time = time.time()
    print(f"[EXTERNAL] Starting metasearch for query: {query} at {start_time:.3f}", flush=True)
    
    try:
        import sys
        python_path = sys.executable
        
        # Start process with Popen for streaming
        process_start = time.time()
        process = subprocess.Popen(
            [python_path, "metasearch/metasearch.py", query],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        print(f"[EXTERNAL] Process started in {time.time() - process_start:.3f}s", flush=True)
        
        results = []
        lines_read = 0
        parse_start = None
        
        try:
            while True:
                line_start = time.time()
                line = process.stdout.readline()
                lines_read += 1
                
                if not line:  # EOF
                    print(f"[EXTERNAL] EOF reached after {lines_read} lines in {time.time() - start_time:.3f}s", flush=True)
                    break
                
                line = line.strip()
                print(f"[EXTERNAL] Line {lines_read} ({time.time() - line_start:.3f}s): {line[:100]}{'...' if len(line) > 100 else ''}", flush=True)
                
                # Check for completion signal
                if line.startswith("Total ") and "results" in line:
                    print(f"[EXTERNAL] Found completion signal: {line} in {time.time() - start_time:.3f}s", flush=True)
                    break
                
                # Parse result lines
                if line.startswith('[') and ']' in line:
                    if parse_start is None:
                        parse_start = time.time()
                        print(f"[EXTERNAL] Started parsing results at {parse_start - start_time:.3f}s", flush=True)
                    
                    try:
                        # Extract source and title
                        bracket_end = line.find(']', line.find(']') + 1)
                        if bracket_end != -1:
                            source_part = line[line.find('[', 1):bracket_end+1]
                            title = line[bracket_end+1:].strip()
                            source = source_part.strip('[]').lower()
                            
                            # Read next lines for URL and snippet
                            url_line = process.stdout.readline()
                            lines_read += 1
                            if url_line:
                                url = url_line.strip()
                                
                                # Try to read snippet
                                snippet_line = process.stdout.readline()
                                lines_read += 1
                                snippet = ""
                                if snippet_line and not snippet_line.strip().startswith('[') and not snippet_line.strip().startswith('http') and snippet_line.strip():
                                    snippet = snippet_line.strip()
                                else:
                                    # Put back the line if it's not a snippet
                                    pass  # Can't put back with readline, but it's ok
                                
                                result = {
                                    'title': title,
                                    'url': url,
                                    'snippet': snippet,
                                    'source': source
                                }
                                results.append(result)
                                print(f"[EXTERNAL] Parsed result #{len(results)}: {source.upper()} - {title[:50]}{'...' if len(title) > 50 else ''}", flush=True)
                    except Exception as parse_error:
                        print(f"[EXTERNAL] Parse error for line: {line}, error: {parse_error}", flush=True)
        
        except Exception as read_error:
            print(f"[EXTERNAL] Read error: {read_error}", flush=True)
        
        # Terminate process
        terminate_start = time.time()
        if process.poll() is None:  # Still running
            print(f"[EXTERNAL] Terminating process after {time.time() - start_time:.3f}s", flush=True)
            process.terminate()
            try:
                process.wait(timeout=1.0)
                print(f"[EXTERNAL] Process terminated gracefully in {time.time() - terminate_start:.3f}s", flush=True)
            except subprocess.TimeoutExpired:
                print(f"[EXTERNAL] Force killing process after timeout", flush=True)
                process.kill()
                process.wait()
        else:
            print(f"[EXTERNAL] Process already finished with code: {process.returncode}", flush=True)
        
        total_time = time.time() - start_time
        print(f"[EXTERNAL] Completed: {len(results)} results in {total_time:.3f}s (avg {total_time/max(1,len(results)):.3f}s per result)", flush=True)
        
        return results
        
    except Exception as e:
        error_time = time.time() - start_time
        print(f"[EXTERNAL] Error after {error_time:.3f}s: {e}", flush=True)
        import traceback
        traceback.print_exc()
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
):
    start_time = time.time()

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

    prewarm(q)

    offset = (page - 1) * 20
    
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
        
    try:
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
            for row in rows:
                boost_urls.append(row["url"])
    except Exception as e:
        print(f"[TRACK] Error fetching collective learning trends: {e}")

    # Parallel search: Rover DB + Metasearch
    rover_task = search_pages(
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
    
    external_task = fetch_external_results(q)
    
    rover_result, external_results = await asyncio.gather(rover_task, external_task)

    rover_results = [
        SearchResult(
            title=hit["title"] or "No Title",
            url=hit["url"],
            snippet=hit["snippet"] or "",
            score=hit["score"] or 0.0,
            favicon_url=ensure_favicon(hit),
        )
        for hit in rover_result["hits"]
    ]

    # Merge results
    print(f"[EXTERNAL] Merging results: {len(rover_results)} Rover + {len(external_results)} Metasearch", flush=True)
    merged_results = merge_results(rover_results, external_results)
    print(f"[EXTERNAL] Merged total: {len(merged_results)} results", flush=True)

    # Background: Save metasearch results to DB
    if external_results:
        background_tasks.add_task(save_external_results_to_db, external_results, q, "metasearch")

    took = (time.time() - start_time) * 1000
    return SearchResponse(
        query=q,
        results=merged_results[:20],
        knowledge_panel=None,
        total_results=rover_result["total"] + len(external_results),
        took_ms=round(took, 2),
    )

@router.get("/search/spellcheck", response_model=SpellCheckResponse)
async def get_spellcheck(
    q: str = Query(..., min_length=1),
    r_lp: Optional[str] = Query("tr")
):
    print(f"[API] Spellcheck requested for q='{q}', lang='{r_lp}'", flush=True)
    correction = await spell_checker.check(q, r_lp or "tr")
    print(f"[API] Spellcheck result for q='{q}': correction='{correction}'", flush=True)
    return SpellCheckResponse(original_query=q, correction=correction)

