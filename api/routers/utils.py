import re
import json
import asyncio
import aiohttp
import os
from dotenv import load_dotenv
from fastapi import APIRouter, Query, Request, Response
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import get_es_client, INDEX_NAME

load_dotenv(override=True)

# --- Configuration Loading ---
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "configs", "api.config")
try:
    with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
        _API_CONFIG = json.load(f)
except Exception:
    _API_CONFIG = {}

AI_MAX_TOKENS_ENABLED = _API_CONFIG.get("ai", {}).get("max_tokens_enabled", False)
AI_MAX_TOKENS_VAL = 8192

AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_URL     = os.getenv("AI_URL", "https://api.groq.com/openai/v1/chat/completions")
AI_MODEL   = os.getenv("AI_MODEL", "llama-3.3-70b-versatile")

SECONDARY_AI_API_KEY = os.getenv("SECONDARY_AI_API_KEY", AI_API_KEY)
SECONDARY_AI_URL     = os.getenv("SECONDARY_AI_URL", "https://openrouter.ai/api/v1/chat/completions")
SECONDARY_AI_MODEL   = os.getenv("SECONDARY_AI_MODEL", "anthropic/claude-3-haiku:beta")

def _get_auth_prefix(key: str) -> str:
    return "Key" if (key and ":" in key and len(key) > 40) else "Bearer"

def _is_prompt_style(url: str) -> bool:
    return "fal.run" in url or "/any-llm" in url

# ── Sticky Fallback State ─────────────────────────────────────
_SECONDARY_AI_FALLBACK_UNTIL = 0.0  # Unix timestamp
_FALLBACK_DURATION = 3 * 3600       # 3 hours in seconds

# ── In-memory cache ──────────────────────────────────────────
_suggestion_cache: dict[str, list[str]] = {}
_CACHE_MAX = 500

# ── Title separator regex ────────────────────────────────────
_SEP = re.compile(r'\s*[\|·—–\-:]\s*')
_NOISE = re.compile(r'\s+')


def _clean_title(raw: str) -> str:
    """Strip site name after separator, lowercase, collapse whitespace."""
    parts = _SEP.split(raw)
    best = parts[0].strip()
    # If first part is too short (e.g., "Go" from "Go - golang.org"), try second
    if len(best) < 4 and len(parts) > 1:
        best = parts[1].strip()
    best = best.lower().rstrip('.:;,')
    best = _NOISE.sub(' ', best).strip()
    return best if len(best) > 2 else ""


def _normalize(s: str) -> str:
    """Ultra-strict normalization for dedup: lowercase, single space, strip."""
    return _NOISE.sub(' ', s.strip().lower()).strip()

router = APIRouter()

async def _call_ai_api(url: str, key: str, model: str, prompt: str, temperature: float = 0.4, max_tokens: int = 400) -> dict | None:
    """Helper to call AI APIs and return parsed JSON."""
    if not key or not url:
        print(f"[History AI] Skipping call: missing key or URL (key: {'set' if key else 'MISSING'}, url: {'set' if url else 'MISSING'})")
        return None
    try:
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"{_get_auth_prefix(key)} {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://rover.com",
                "X-Title": "Rover Search"
            }
            if _is_prompt_style(url):
                payload = {
                    "model": model,
                    "prompt": prompt,
                    "temperature": temperature,
                }
            else:
                payload = {
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                    "stream": False,
                    "response_format": {"type": "json_object"}
                }
            if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
            print(f"[History AI] URL: {url} | Payload: {json.dumps(payload)}")
            async with session.post(url, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                print(f"[History AI] API Status: {resp.status}")
                if resp.status != 200:
                    text = await resp.text()
                    print(f"[History AI] Error response: {text}")
                    return None
                
                text = await resp.text()
                print(f"[History AI] Raw Response: {text}")
                try:
                    data = json.loads(text)
                except:
                    print(f"[History AI] JSON Parse error. Raw text: {text}")
                    return None

                ans = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                # Clean up markdown artifacts that AI sometimes adds
                if "```json" in ans: ans = ans.split("```json")[1].split("```")[0]
                elif "```" in ans: ans = ans.split("```")[1].split("```")[0]
                
                # Remove bold markers (**) that break JSON
                ans = ans.replace("**", "")
                
                try:
                    return json.loads(ans.strip())
                except:
                    print(f"[History AI] AI Result Parse error. Content: {ans}")
                    return None
    except Exception:
        return None

async def _ai_generate_suggestions(raw_titles: list[str], query: str) -> list[str]:
    """
    Uses AI to generate 10 UNIQUE, DIVERSE search suggestions based on the
    raw page titles found for this query.
    """
    if not SECONDARY_AI_API_KEY or not raw_titles:
        return []

    titles_text = "\n".join(f"{i+1}. {t}" for i, t in enumerate(raw_titles[:12]))

    prompt = (
        f"A user is typing: \"{query}\"\n"
        f"Below are {len(raw_titles[:12])} page titles from search results.\n\n"
        f"{titles_text}\n\n"
        f"Generate exactly 10 UNIQUE autocomplete suggestions. Rules:\n"
        f"1. Each suggestion must be DIFFERENT from every other — no duplicates or near-duplicates\n"
        f"2. Short: 2-6 words, like a real Google autocomplete\n"
        f"3. Each must START with or be closely related to \"{query}\"\n"
        f"4. Cover different angles: how-to, what-is, versions, alternatives, troubleshooting, comparisons\n"
        f"5. Same language as the query\n"
        f"6. Lowercase only\n\n"
        f"RESPOND ONLY with a JSON array of 10 unique strings. NOTHING ELSE."
    )

    data = await _call_ai_api(str(SECONDARY_AI_URL), str(SECONDARY_AI_API_KEY), str(SECONDARY_AI_MODEL), prompt, 0.8, 300)
    if data and isinstance(data, list):
        results = []
        seen = set()
        for x in data:
            if not isinstance(x, str): continue
            norm = _normalize(x)
            if norm and len(norm) > 2 and norm not in seen:
                seen.add(norm)
                results.append(norm)
        return results
    return []


def _make_fallback_suggestions(raw_titles: list[str], query: str) -> list[str]:
    """
    Fast fallback: clean raw titles into search-like suggestions.
    Used when AI is unavailable or returns bad results.
    """
    q_norm = _normalize(query)
    results = []
    seen = {q_norm}

    for title in raw_titles:
        cleaned = _clean_title(title)
        norm = _normalize(cleaned)
        if norm and norm not in seen and len(norm) < 60:
            seen.add(norm)
            results.append(norm)
        if len(results) >= 10:
            break

    return results


@router.get("/suggest")
async def suggest(q: str = Query(..., min_length=1)):
    """
    Streaming progressive autocomplete suggestions.
    1. Instantly yields raw titles/keywords.
    2. Yields AI-refined suggestions in stage 2.
    """
    async def suggestion_generator():
        q_lower = q.strip().lower()
        
        # ── Stage 0: Cache ───────────────────────────────────
        if q_lower in _suggestion_cache:
            yield json.dumps({"type": "initial", "suggestions": _suggestion_cache[q_lower]}) + "\n"
            return

        # ── Stage 1: Raw Extraction (Fast) ───────────────────
        raw_titles = []
        try:
            es = get_es_client()
            result = await es.search(
                index=INDEX_NAME,
                body={
                    "query": {
                        "bool": {
                            "should": [
                                {"prefix": {"title.raw": {"value": q_lower, "boost": 2.0}}},
                                {"match": {"title": {"query": q, "operator": "and", "fuzziness": "AUTO", "boost": 1.5}}},
                            ]
                        }
                    },
                    "size": 15,
                    "_source": ["title"],
                },
            )
            seen_raw = set()
            for hit in result["hits"]["hits"]:
                title = (hit["_source"].get("title") or "").strip()
                t_lower = title.lower()
                cleaned = _clean_title(title)
                if cleaned and cleaned.lower() not in seen_raw:
                    seen_raw.add(cleaned.lower())
                    raw_titles.append(cleaned)
                if len(raw_titles) >= 10: break
        except Exception: pass

        if not raw_titles:
            async with get_db_connection() as conn:
                rows = await conn.fetch("SELECT word FROM keywords WHERE word LIKE $1 LIMIT 10", f"{q_lower}%")
                raw_titles = [r['word'] for r in rows]

        yield json.dumps({"type": "initial", "suggestions": raw_titles}) + "\n"

        # ── Stage 2: AI Refinement (Claude-3-Haiku) ──────────
        if SECONDARY_AI_API_KEY and raw_titles:
            try:
                prompt = (
                    f"Transform these raw search titles into 10 diverse, natural search autocomplete suggestions starting with or strongly related to '{q}'. "
                    "Respond ONLY with a JSON list of 10 strings in the same language."
                )
                async with aiohttp.ClientSession() as session:
                    if _is_prompt_style(SECONDARY_AI_URL):
                        payload = {
                            "model": SECONDARY_AI_MODEL,
                            "prompt": prompt,
                            "temperature": 0.7,
                        }
                    else:
                        payload = {
                            "model": SECONDARY_AI_MODEL,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.7,
                            "response_format": {"type": "json_object"}
                        }
                    if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL

                    headers = {
                        "Authorization": f"{_get_auth_prefix(SECONDARY_AI_API_KEY)} {SECONDARY_AI_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://rover.com",
                        "X-Title": "Rover Search"
                    }
                    print(f"[Suggest AI] URL: {SECONDARY_AI_URL} | Payload: {json.dumps(payload)}")
                    async with session.post(SECONDARY_AI_URL, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=3)) as resp:
                        print(f"[Suggest AI] Status: {resp.status}")
                        if resp.status == 200:
                            data = await resp.json(content_type=None)
                            print(f"[Suggest AI] Response: {json.dumps(data)}")
                            ans = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                            
                            # Robust JSON extraction
                            clean = ans
                            if "```json" in clean: clean = clean.split("```json")[-1].split("```")[0]
                            elif "```" in clean: clean = clean.split("```")[-1].split("```")[0]
                            
                            try:
                                refined = json.loads(clean.strip())
                            except:
                                # Final fallback for sloppy output
                                match = re.search(r'(\[.*\]|\{.*\})', clean, re.DOTALL)
                                refined = json.loads(match.group(0)) if match else []
                            if isinstance(refined, list) and len(refined) >= 5:
                                final = [_normalize(x) for x in refined[:10] if _normalize(x)]
                                _suggestion_cache[q_lower] = final
                                yield json.dumps({"type": "refined", "suggestions": final}) + "\n"
            except Exception: pass

    from fastapi.responses import StreamingResponse
    return StreamingResponse(suggestion_generator(), media_type="application/x-ndjson")


@router.get("/stats")
async def stats():
    async with get_db_connection() as conn:
        page_count = await conn.fetchval("SELECT COUNT(*) FROM pages")
        keyword_count = await conn.fetchval("SELECT COUNT(*) FROM keywords")

    es_count = 0
    try:
        es = get_es_client()
        result = await es.count(index=INDEX_NAME)
        es_count = result.get("count", 0)
    except Exception:
        pass

    return {
        "indexed_pages": page_count,
        "indexed_keywords": keyword_count,
        "elasticsearch_docs": es_count,
        "status": "healthy",
    }


@router.get("/history")
async def history_intelligence(q: str = Query(None)):
    """
    AI-powered search history intelligence.
    Takes a comma-separated list of recent searches and groups them into 
    logical 'Research Paths' or 'Smart Suggestions'.
    """
    global _SECONDARY_AI_FALLBACK_UNTIL
    if not q:
        return {"groups": []}

    terms = [t.strip() for t in q.split(",") if t.strip()]
    if not terms:
        return {"groups": []}

    # Even for 1 term, group it with smart suggestions
    if len(terms) < 1:
        return {"groups": []}

    prompt = (
        f"Analyze these recent search terms: {', '.join(terms)}\n\n"
        "TASK: Group these or use them to create 2-3 logical 'Research Paths' (categories like 'Politics', 'Science', 'Gaming', 'Life').\n"
        "Even if there is only one term, create a category for it and suggest highly relevant, trending next steps.\n"
        "For each group, provide:\n"
        "1. A short, bold title (e.g., 'Core Research', 'Tech Exploration')\n"
        "2. The original search terms that fit there\n"
        "3. 3-4 NEW, smart, trending related terms the user should explore next.\n\n"
        "Rules:\n"
        "1. Be creative and helpful. If searches are random, find a 'Miscellaneous' or 'Broad Exploration' angle.\n"
        "2. Same language as input.\n"
        "3. Respond ONLY with a JSON object: "
        '{"groups": [{"title": "Technology", "items": ["react"], "suggestions": ["nextjs 14", "server components", "tailwind css"]}]}'
    )

    import time
    now = time.time()
    use_primary = now < _SECONDARY_AI_FALLBACK_UNTIL

    if not use_primary:
        # Try Secondary AI first
        data = await _call_ai_api(str(SECONDARY_AI_URL), str(SECONDARY_AI_API_KEY), str(SECONDARY_AI_MODEL), prompt, 0.4, 400)
        if data and isinstance(data, dict) and "groups" in data:
            return data
        
        # If Secondary failed, activate fallback for 3 hours
        _SECONDARY_AI_FALLBACK_UNTIL = now + _FALLBACK_DURATION
        print(f"[History AI] Secondary AI failed or invalid. Fallback to Primary active for 3 hours.")

    # Try Primary AI (Fallback or forced)
    data = await _call_ai_api(str(AI_URL), str(AI_API_KEY), str(AI_MODEL), prompt, 0.4, 400)
    if data and isinstance(data, dict) and "groups" in data:
        return data

    print(f"[History AI] Final Fallback triggered for query: {q}")

    # Final hardcoded fallback
    return {
        "groups": [
            {"title": "Recent Searches", "items": terms[:8]}
        ]
    }


from fastapi.responses import RedirectResponse
from urllib.parse import urlparse

# ── Analytics Buffer (zero-impact on search) ─────────────────
_analytics_buffer: list[tuple] = []
_analytics_flush_task: asyncio.Task | None = None
_ANALYTICS_FLUSH_INTERVAL = 10  # seconds
_ANALYTICS_FLUSH_SIZE = 50      # max items before forced flush

async def _flush_analytics_buffer():
    """Flush buffered analytics to DB in a single bulk insert."""
    global _analytics_buffer
    if not _analytics_buffer:
        return
    batch = _analytics_buffer[:]
    _analytics_buffer = []
    try:
        async with get_db_connection() as conn:
            await conn.executemany(
                """
                INSERT INTO api_analytics (endpoint, target_url, r_src, r_ua, r_cli, r_sv, r_csrf, r_ei, r_sig, r_vid, r_oq, r_lp, ip_address)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                """,
                batch
            )
    except Exception as e:
        print(f"[ANALYTICS FLUSH ERROR] {e}")

async def _analytics_flush_loop():
    """Background loop that flushes analytics every N seconds."""
    while True:
        await asyncio.sleep(_ANALYTICS_FLUSH_INTERVAL)
        await _flush_analytics_buffer()

def _ensure_flush_loop():
    """Start the background flush loop if not already running."""
    global _analytics_flush_task
    if _analytics_flush_task is None or _analytics_flush_task.done():
        _analytics_flush_task = asyncio.create_task(_analytics_flush_loop())

async def _log_api_analytics(endpoint: str, target_url: str, r_src: str, r_ua: str, r_cli: str, r_sv: str, r_csrf: str, ip: str, r_ei: str = None, r_sig: str = None, r_vid: str = None, r_oq: str = None, r_lp: str = None):
    """Buffer analytics — never touches DB directly, zero search impact."""
    _analytics_buffer.append((endpoint, target_url, r_src, r_ua, r_cli, r_sv, r_csrf, r_ei, r_sig, r_vid, r_oq, r_lp, ip))
    _ensure_flush_loop()
    if len(_analytics_buffer) >= _ANALYTICS_FLUSH_SIZE:
        await _flush_analytics_buffer()

@router.get("/favicon")
async def favicon_resolver(
    request: Request,
    url: str = Query(..., description="Target URL to fetch favicon for"),
    metadata: Optional[str] = Query(None, description="Return metadata JSON instead of image"),
    proxy: Optional[bool] = Query(False, description="Proxy the image through server to bypass CORS"),
    r_src: Optional[str] = Query(None, description="Rover source identifier (e.g. hp, srp)"),
    r_ua: Optional[str] = Query(None, description="Rover user action / platform type"),
    r_cli: Optional[str] = Query(None, description="Rover client identifier (e.g. r_sapi)"),
    r_sv: Optional[str] = Query(None, description="Rover Search Validation token"),
    r_csrf: Optional[str] = Query(None, description="Rover CSRF protection token")
):
    """
    High-quality favicon resolver matching shortcut functionality.
    Waits to find the highest-res icon (like apple-touch-icon) rather than instantly returning /favicon.ico.
    
    If proxy=true, fetches the image and serves it directly (bypasses CORS).
    """
    # Background log the request
    client_ip = request.client.host if request.client else "unknown"
    asyncio.create_task(_log_api_analytics(
        "/api/favicon", url, r_src, r_ua, r_cli, r_sv, r_csrf, client_ip
    ))

    if not url.startswith("http"):
        url = "https://" + url

    from urllib.parse import urlparse
    from fastapi.responses import RedirectResponse, Response
    
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if not domain:
            return RedirectResponse(f"{url}/favicon.ico")
    except Exception:
        return RedirectResponse(f"{url}/favicon.ico")

    from lib.favicon import get_favicon_info, _image_bytes_cache

    # PROXY MODE: Direct image fetch (URL is already a favicon URL)
    if proxy:
        try:
            import httpx
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
                img_resp = await client.get(url)
                if img_resp.status_code == 200:
                    ct = img_resp.headers.get("content-type", "image/x-icon").split(";")[0].strip()
                    response = Response(content=img_resp.content, media_type=ct)
                    response.headers["Cache-Control"] = "public, max-age=86400"
                    response.headers["Access-Control-Allow-Origin"] = "*"
                    return response
        except Exception as e:
            print(f"[FAVICON PROXY] Failed to proxy {url}: {e}")
            # Fallback to letter icon
            from lib.favicon import LetterIcon
            svg = LetterIcon.generate_svg(domain)
            return Response(content=svg, media_type="image/svg+xml")

    # Wait for the high quality info (takes up to 10s if not cached, just like shortcuts)
    info = await get_favicon_info(url)
    best_url = info.get("url")
    color = info.get("color")

    if metadata in ["1", "true", "True"]:
        return {
            "status": "success",
            "url": url,
            "domain": domain,
            "best_favicon_url": best_url,
            "extracted_color": color,
            "rover_params": {
                "r_src": r_src,
                "r_ua": r_ua,
                "r_cli": r_cli,
                "r_sv": r_sv,
                "r_csrf": r_csrf
            }
        }

    # 0. DIRECT BYTES — always preferred (zero CORS/ORB, same-origin response)
    if domain in _image_bytes_cache:
        img_bytes, img_ct = _image_bytes_cache[domain]
        response = Response(content=img_bytes, media_type=img_ct)
        response.headers["Cache-Control"] = "public, max-age=86400"
        response.headers["Access-Control-Allow-Origin"] = "*"
        return response

    # 2. REDIRECT (default)
    if best_url:
        resp = RedirectResponse(best_url)
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp

    resp = RedirectResponse(f"https://{domain}/favicon.ico")
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp

@router.get("/favicon/color")
async def favicon_color(url: str = Query(..., description="Target URL to fetch favicon info for")):
    """
    Returns high-res favicon URL and its dominant color.
    First checks DB, then crawls if not found.
    """
    from lib.favicon import get_favicon_info, _save_to_db_and_es, _cache, _color_cache
    from lib.db import get_db_connection
    from urllib.parse import urlparse
    
    # Check DB first (exact domain match)
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        origin = f"{parsed.scheme}://{domain}"
        
        async with get_db_connection() as conn:
            row = await conn.fetchrow(
                "SELECT favicon_url, main_color FROM pages WHERE url LIKE $1 AND favicon_url IS NOT NULL LIMIT 1",
                f"{origin}%"
            )
            if row and row['favicon_url']:
                # Cache it
                _cache[domain] = row['favicon_url']
                if row['main_color']:
                    _color_cache[domain] = row['main_color']
                
                return {
                    "url": row['favicon_url'],
                    "color": row['main_color'] or "#3b82f6"
                }
    except Exception:
        pass
    
    # Not in DB, crawl it
    info = await get_favicon_info(url)
    
    # Save to DB in background
    if info.get("url"):
        asyncio.create_task(_save_to_db_and_es(url, info["url"], info.get("color")))
    
    return info


@router.get("/fetch")
async def universal_fetch_proxy(
    request: Request,
    url: str = Query(..., description="Target URL to fetch"),
    r_src: Optional[str] = Query(None),
    r_ua: Optional[str] = Query(None),
    r_cli: Optional[str] = Query(None),
    r_sv: Optional[str] = Query(None),
    r_csrf: Optional[str] = Query(None)
):
    """
    Universal CORS bypass proxy. Fetches any external resource and serves it with proper headers.
    
    Examples:
    - /api/fetch?url=https://api.github.com/users/octocat
    - /api/fetch?url=https://example.com/image.png
    - /api/fetch?url=https://httpbin.org/json
    
    Supports: JSON, HTML, images, videos, any content type
    """
    from fastapi.responses import Response
    import httpx
    
    # Log analytics
    client_ip = request.client.host if request.client else "unknown"
    asyncio.create_task(_log_api_analytics(
        "/api/fetch", url, r_src, r_ua, r_cli, r_sv, r_csrf, client_ip
    ))
    
    if not url.startswith("http"):
        return Response(content="Invalid URL", status_code=400)
    
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })
            
            if response.status_code != 200:
                return Response(
                    content=f"Upstream returned {response.status_code}",
                    status_code=response.status_code
                )
            
            content_type = response.headers.get("content-type", "application/octet-stream")
            
            return Response(
                content=response.content,
                media_type=content_type,
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Cache-Control": "public, max-age=3600",
                    "X-Proxied-From": url
                }
            )
    except Exception as e:
        return Response(
            content=f"Fetch failed: {str(e)}",
            status_code=502
        )
