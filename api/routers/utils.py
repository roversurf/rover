import re
import json
import asyncio
import aiohttp
import os
import urllib.parse
from dotenv import load_dotenv
from fastapi import APIRouter, Query, Request, Response
from typing import Optional
from lib.db import get_db_connection
from lib.search_engine import get_es_client, INDEX_NAME

load_dotenv()  # real environment variables win over .env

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


async def _fetch_internal_suggest(q: str) -> list[str]:
    """Fetch suggestions from internal DB (click_logs history + keywords) and ES titles."""
    import time as _time
    t0 = _time.perf_counter()
    q_lower = q.strip().lower()
    results = []
    seen = set()

    # 1. click_logs — kullanıcıların daha önce aradığı sorgular (en çok tıklananlar önce)
    try:
        async with get_db_connection() as conn:
            rows = await conn.fetch(
                """
                SELECT query, COUNT(*) as cnt
                FROM click_logs
                WHERE LOWER(query) LIKE $1
                GROUP BY query
                ORDER BY cnt DESC, LENGTH(query) ASC
                LIMIT 5
                """,
                f"{q_lower}%"
            )
            for r in rows:
                w = _normalize(r['query'])
                if w and w not in seen:
                    seen.add(w)
                    results.append(w)
    except Exception:
        pass

    # 2. keywords tablosu (varsa)
    try:
        async with get_db_connection() as conn:
            rows = await conn.fetch(
                "SELECT word FROM keywords WHERE LOWER(word) LIKE $1 ORDER BY LENGTH(word) ASC LIMIT 5",
                f"{q_lower}%"
            )
            for r in rows:
                w = _normalize(r['word'])
                if w and w not in seen:
                    seen.add(w)
                    results.append(w)
    except Exception:
        pass

    # 3. ElasticSearch titles
    try:
        es = get_es_client()
        res = await es.search(
            index=INDEX_NAME,
            request_timeout=0.25,
            body={
                "query": {
                    "bool": {
                        "should": [
                            {"prefix": {"title.raw": {"value": q_lower, "boost": 2.0}}},
                            {"match": {"title": {"query": q, "operator": "and", "fuzziness": "AUTO", "boost": 1.5}}},
                        ]
                    }
                },
                "size": 8,
                "_source": ["title"],
            },
        )
        for hit in res["hits"]["hits"]:
            title = (hit["_source"].get("title") or "").strip()
            cleaned = _clean_title(title)
            norm = _normalize(cleaned)
            if norm and norm not in seen:
                seen.add(norm)
                results.append(norm)
    except Exception:
        pass

    return results

async def _fetch_ddg_suggest(session: aiohttp.ClientSession, q: str) -> list[str]:
    """Fetch suggestions from DuckDuckGo (Primary external provider)."""
    try:
        url = f"https://duckduckgo.com/ac/?q={urllib.parse.quote(q)}&type=list"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
                    return [_normalize(x) for x in data[1] if _normalize(x)]
    except Exception:
        pass
    return []

async def _fetch_google_suggest(session: aiohttp.ClientSession, q: str) -> list[str]:
    """Fetch suggestions from Google Autosuggest."""
    try:
        url = f"https://suggestqueries.google.com/complete/search?client=chrome&q={urllib.parse.quote(q)}"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
                    return [_normalize(x) for x in data[1] if _normalize(x)]
    except Exception:
        pass
    return []

async def _fetch_yandex_suggest(session: aiohttp.ClientSession, q: str) -> list[str]:
    """Fetch suggestions from Yandex Suggest."""
    try:
        url = f"https://suggest.yandex.ru/suggest-ff.cgi?part={urllib.parse.quote(q)}"
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
                    return [_normalize(x) for x in data[1] if _normalize(x)]
    except Exception:
        pass
    return []

async def _fetch_yahoo_suggest(session: aiohttp.ClientSession, q: str) -> list[str]:
    """Fetch suggestions from Yahoo Suggest."""
    try:
        url = f"https://search.yahoo.com/sugg/gossip/gossip-us-fast/?output=sd1&command={urllib.parse.quote(q)}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                if isinstance(data, dict) and "gossip" in data and "results" in data["gossip"]:
                    return [_normalize(r.get("key", "")) for r in data["gossip"]["results"] if _normalize(r.get("key", ""))]
    except Exception:
        pass
    return []


_suggest_session: aiohttp.ClientSession | None = None


def _get_suggest_session() -> aiohttp.ClientSession:
    """One keep-alive session per worker: no TLS handshake per keystroke."""
    global _suggest_session
    if _suggest_session is None or _suggest_session.closed:
        _suggest_session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(limit=100, ttl_dns_cache=600, keepalive_timeout=60),
            timeout=aiohttp.ClientTimeout(total=1.2),
        )
    return _suggest_session


SUGGEST_DEADLINE = 0.35  # seconds: after this, whatever arrived is final


async def warm_suggest_connections():
    """Keep TLS connections to suggestion providers open (cold ~0.5 s, warm ~0.08 s)."""
    while True:
        try:
            session = _get_suggest_session()
            await asyncio.gather(
                _fetch_google_suggest(session, "a"), _fetch_ddg_suggest(session, "a"),
                _fetch_yandex_suggest(session, "a"), _fetch_yahoo_suggest(session, "a"),
                return_exceptions=True)
        except Exception:
            pass
        await asyncio.sleep(45)


@router.get("/suggest")
async def suggest(q: str = Query(..., min_length=1, max_length=200)):
    """
    Autocomplete. Streams NDJSON lines; the search box shows each line as it arrives:
      1. cached answer (shared across workers) -> one line, done
      2. otherwise the first provider that answers is sent immediately,
         then one merged line when the rest arrive (max SUGGEST_DEADLINE).
    Order: Rover's own popular searches, Google, DuckDuckGo, Yandex, Yahoo.
    """
    from lib import cache as _cache
    q_lower = q.strip().lower()
    key = _cache.make_key("sug", q_lower)

    async def gen():
        mem = _suggestion_cache.get(q_lower)
        if mem:
            yield json.dumps({"type": "initial", "suggestions": mem}) + "\n"
            return
        entry = await _cache.get("sug", key, timeout=0.05)
        if entry and entry["age"] < 86400:
            _suggestion_cache[q_lower] = entry["data"]["s"]
            yield json.dumps({"type": "initial", "suggestions": entry["data"]["s"]}) + "\n"
            return

        session = _get_suggest_session()
        order = ["internal", "google", "ddg", "yandex", "yahoo"]
        tasks = {
            "internal": asyncio.ensure_future(asyncio.wait_for(_fetch_internal_suggest(q), 0.3)),
            "google": asyncio.ensure_future(_fetch_google_suggest(session, q)),
            "ddg": asyncio.ensure_future(_fetch_ddg_suggest(session, q)),
            "yandex": asyncio.ensure_future(_fetch_yandex_suggest(session, q)),
            "yahoo": asyncio.ensure_future(_fetch_yahoo_suggest(session, q)),
        }
        got: dict[str, list] = {}

        def merged() -> list[str]:
            seen, out = set(), []
            for name in order:
                for item in got.get(name) or []:
                    norm = _normalize(item)
                    if norm and norm not in seen:
                        seen.add(norm)
                        out.append(norm)
            return out[:10]

        loop = asyncio.get_running_loop()
        deadline = loop.time() + SUGGEST_DEADLINE
        hard_deadline = loop.time() + 1.2   # only if nothing at all has arrived yet
        pending = {t: n for n, t in tasks.items()}
        sent_first = False
        t0 = loop.time()
        while pending:
            limit = deadline if sent_first else hard_deadline
            if loop.time() >= limit:
                break
            wake = limit if sent_first else min(limit, max(t0 + 0.15, loop.time() + 0.01))
            done, _ = await asyncio.wait(pending.keys(), timeout=wake - loop.time(),
                                         return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                name = pending.pop(t)
                try:
                    got[name] = t.result() or []
                except Exception:
                    got[name] = []
            # First paint: Google's list (best quality), or any provider after 150 ms.
            if not sent_first and (got.get("google") or (
                    loop.time() - t0 >= 0.15 and any(got.get(n) for n in ("ddg", "yandex", "yahoo")))):
                sent_first = True
                yield json.dumps({"type": "initial", "suggestions": merged()}) + "\n"
        if pending:
            # Don't cancel slow providers: let them finish, warm their connections
            # and complete the cached entry for the next keystroke.
            async def _complete(rest=dict(pending)):
                await asyncio.wait(rest.keys(), timeout=2)
                for t, n in rest.items():
                    if t.done() and not t.cancelled() and t.exception() is None:
                        got[n] = t.result() or []
                full = merged()
                if full:
                    _suggestion_cache[q_lower] = full
                    await _cache.put("sug", key, q_lower, {"s": full}, quality=len(full))
            asyncio.create_task(_complete())
        final = merged()
        if final:
            _suggestion_cache[q_lower] = final
            if len(_suggestion_cache) > 20000:
                for k in list(_suggestion_cache)[:5000]:
                    _suggestion_cache.pop(k, None)
            asyncio.create_task(_cache.put("sug", key, q_lower, {"s": final}, quality=len(final)))
        yield json.dumps({"type": "refined" if sent_first else "initial", "suggestions": final}) + "\n"

    from fastapi.responses import StreamingResponse
    return StreamingResponse(gen(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "public, max-age=300", "X-Accel-Buffering": "no"})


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
        import time
        proxy_start = time.time()
        print(f"[FAVICON PROXY] Proxying {url}")
        try:
            import httpx
            async with httpx.AsyncClient(timeout=3.0, follow_redirects=True, verify=False) as client:
                img_resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                elapsed = (time.time() - proxy_start) * 1000
                print(f"[FAVICON PROXY] Success in {elapsed:.1f}ms, status={img_resp.status_code}")
                
                if img_resp.status_code == 200:
                    ct = img_resp.headers.get("content-type", "image/x-icon").split(";")[0].strip()
                    response = Response(content=img_resp.content, media_type=ct)
                    response.headers["Cache-Control"] = "public, max-age=86400"
                    response.headers["Access-Control-Allow-Origin"] = "*"
                    return response
        except Exception as e:
            elapsed = (time.time() - proxy_start) * 1000
            print(f"[FAVICON PROXY] Failed in {elapsed:.1f}ms: {e}")
            # Fallback to letter icon
            from lib.favicon import LetterIcon
            try:
                parsed_domain = urlparse(url).netloc or url.split('/')[2]
            except:
                parsed_domain = "?"
            svg = LetterIcon.generate_svg(parsed_domain)
            return Response(content=svg, media_type="image/svg+xml")

    if metadata in ["1", "true", "True"]:
        info = await get_favicon_info(url)
        return {
            "status": "success",
            "url": url,
            "domain": domain,
            "best_favicon_url": info.get("url"),
            "extracted_color": info.get("color"),
            "rover_params": {"r_src": r_src, "r_ua": r_ua, "r_cli": r_cli, "r_sv": r_sv, "r_csrf": r_csrf},
        }

    from lib import favicons
    got = await favicons.get(url)
    if got:
        icon, ct, _color = got
        return _favicon_response(icon, ct, 7 * 86400)
    from lib.favicon import LetterIcon
    host = favicons.host_of(url) or domain
    svg = LetterIcon.generate_svg(host, "#3b82f6")
    return _favicon_response(svg.encode("utf-8") if isinstance(svg, str) else svg, "image/svg+xml", 6 * 3600)


def _favicon_response(content: bytes, media_type: str, max_age: int):
    from fastapi.responses import Response
    res = Response(content=content, media_type=media_type)
    # Browsers and the CDN keep icons; stale copies are fine while we refresh.
    res.headers["Cache-Control"] = f"public, max-age={max_age}, stale-while-revalidate=604800"
    res.headers["Access-Control-Allow-Origin"] = "*"
    res.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    res.headers["Timing-Allow-Origin"] = "*"
    return res


@router.get("/favicon/color")
async def favicon_color(url: str = Query(..., description="Target URL to fetch favicon info for")):
    """Dominant colour of a site's icon (same exact-host store as /favicon)."""
    from lib import favicons
    from fastapi.responses import JSONResponse
    host = favicons.host_of(url)
    got = await favicons.get(url, wait=1.5)
    body = {"url": f"/api/favicon?url={host}", "color": (got[2] if got and got[2] else "#3b82f6"),
            "domain": host, "found": bool(got)}
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=86400"})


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