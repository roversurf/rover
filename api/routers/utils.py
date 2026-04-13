import re
import json
import asyncio
import aiohttp
import os
from dotenv import load_dotenv
from fastapi import APIRouter, Query
from lib.db import get_db_connection
from lib.search_engine import get_es_client, INDEX_NAME

load_dotenv(override=True)

router = APIRouter()

AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_URL     = os.getenv("AI_URL", "https://api.groq.com/openai/v1/chat/completions")
AI_MODEL   = os.getenv("AI_MODEL", "llama-3.3-70b-versatile")

SECONDARY_AI_API_KEY = os.getenv("SECONDARY_AI_API_KEY", AI_API_KEY)
SECONDARY_AI_URL     = os.getenv("SECONDARY_AI_URL", "https://openrouter.ai/api/v1/chat/completions")
SECONDARY_AI_MODEL   = os.getenv("SECONDARY_AI_MODEL", "anthropic/claude-3-haiku:beta")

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


async def _call_ai_api(url: str, key: str, model: str, prompt: str, temperature: float = 0.4, max_tokens: int = 400) -> dict | None:
    """Helper to call AI APIs and return parsed JSON."""
    if not key or not url:
        print(f"[History AI] Skipping call: missing key or URL (key: {'set' if key else 'MISSING'}, url: {'set' if url else 'MISSING'})")
        return None
    try:
        async with aiohttp.ClientSession() as session:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            }
            headers = {
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://rover.com",
                "X-Title": "Rover Search"
            }
            async with session.post(url, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                print(f"[History AI] API: {url} | Status: {resp.status}")
                if resp.status != 200:
                    print(f"[History AI] Error response: {await resp.text()}")
                    return None
                
                text = await resp.text()
                try:
                    data = json.loads(text)
                except:
                    print(f"[History AI] JSON Parse error. Raw text: {text}")
                    return None

                ans = (data["choices"][0]["message"]["content"] or "").strip()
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
                    payload = {
                        "model": SECONDARY_AI_MODEL,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.7,
                        "max_tokens": 250,
                    }
                    headers = {
                        "Authorization": f"Bearer {SECONDARY_AI_API_KEY}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://rover.com",
                        "X-Title": "Rover Search"
                    }
                    async with session.post(SECONDARY_AI_URL, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=3)) as resp:
                        if resp.status == 200:
                            data = await resp.json(content_type=None)
                            ans = (data["choices"][0]["message"]["content"] or "").strip()
                            if "```json" in ans: ans = ans.split("```json")[1].split("```")[0]
                            elif "```" in ans: ans = ans.split("```")[1].split("```")[0]
                            
                            refined = json.loads(ans.strip())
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

@router.get("/favicon")
async def favicon_resolver(url: str = Query(..., description="Target URL to fetch favicon for")):
    """
    Non-blocking favicon resolver. Returns INSTANTLY always.
    """
    if not url.startswith("http"):
        url = "https://" + url

    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        origin = f"{parsed.scheme}://{domain}"
        if not domain:
            print(f"[Favicon] NO DOMAIN for url={url} → fallback redirect")
            return RedirectResponse(f"{url}/favicon.ico")
    except Exception:
        print(f"[Favicon] PARSE ERROR for url={url} → fallback redirect")
        return RedirectResponse(f"{url}/favicon.ico")

    from lib.favicon import _cache, _color_cache, _image_bytes_cache, _bg_worker, LetterIcon
    from fastapi.responses import Response

    in_bytes = domain in _image_bytes_cache
    in_cache = domain in _cache
    in_color = domain in _color_cache
    cached_url = _cache.get(domain, "N/A")
    print(f"[Favicon] REQUEST domain={domain} | in_bytes={in_bytes} | in_cache={in_cache} (url={cached_url}) | in_color={in_color}")

    # 0. DIRECT BYTES — always preferred (zero CORS/ORB, same-origin response)
    if domain in _image_bytes_cache:
        img_bytes, img_ct = _image_bytes_cache[domain]
        print(f"[Favicon] → STEP 0: SERVING BYTES DIRECTLY | domain={domain} | content_type={img_ct} | size={len(img_bytes)} bytes")
        response = Response(content=img_bytes, media_type=img_ct)
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response

    # 1. High-res URL Cache Hit (no bytes yet — redirect + trigger bg_worker for bytes)
    if domain in _cache:
        cached = _cache[domain]
        if not cached.endswith("/favicon.ico"):
            print(f"[Favicon] → STEP 1: REDIRECT to high-res URL | domain={domain} | url={cached} | triggering bg_worker")
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(_bg_worker(url, domain))
            except Exception:
                pass
            response = RedirectResponse(cached)
            response.headers["Cache-Control"] = "public, max-age=86400"
            return response
        else:
            print(f"[Favicon] → STEP 1: SKIP (cached URL ends with /favicon.ico) | domain={domain} | cached={cached}")

    # 1.5. Database fast-path (Restore cache from previous runs if API restarted)
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        if pool:
            async with pool.acquire() as conn:
                row = await conn.fetchrow("SELECT favicon_url FROM pages WHERE url LIKE $1 AND favicon_url IS NOT NULL LIMIT 1", f"{origin}%")
                if row and row["favicon_url"]:
                    fav = row["favicon_url"]
                    _cache[domain] = fav
                    print(f"[Favicon] → STEP 1.5: DB HIT | domain={domain} | db_favicon={fav} | triggering bg_worker")
                    # Always trigger bg_worker to populate _image_bytes_cache
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(_bg_worker(url, domain))
                    except Exception:
                        pass
                    if not fav.endswith("/favicon.ico"):
                        print(f"[Favicon] → STEP 1.5: REDIRECT to DB favicon | domain={domain} | url={fav}")
                        response = RedirectResponse(fav)
                        response.headers["Cache-Control"] = "public, max-age=86400"
                        return response
                    else:
                        print(f"[Favicon] → STEP 1.5: DB favicon ends with /favicon.ico, continuing | domain={domain}")
                else:
                    print(f"[Favicon] → STEP 1.5: DB MISS | domain={domain}")
    except Exception as e:
        print(f"[Favicon] → STEP 1.5: DB ERROR | domain={domain} | error={e}")

    # 2. LetterIcon Fallback if we have color but no icon bytes (yet)
    if domain in _color_cache:
        div_name = domain.split('.')[0]
        color = _color_cache[domain]
        print(f"[Favicon] → STEP 2: LETTERICON SVG | domain={domain} | letter={div_name[0].upper()} | color={color}")
        svg_data = LetterIcon.generate_svg(div_name, color)
        try:
            import base64
            b64_str = svg_data.split(",", 1)[-1]
            decoded = base64.b64decode(b64_str)
            response = Response(content=decoded, media_type="image/svg+xml")
            response.headers["Cache-Control"] = "public, max-age=3600"
            return response
        except Exception:
            response = RedirectResponse(f"{origin}/favicon.ico")
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            return response

    # 3. Default Fallback + Background Fetch
    print(f"[Favicon] → STEP 3: FULL FALLBACK | domain={domain} | redirect to {origin}/favicon.ico | triggering bg_worker")
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_bg_worker(url, domain))
    except Exception:
        pass

    resp = RedirectResponse(f"{origin}/favicon.ico")
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

@router.get("/favicon/color")
async def favicon_color(url: str = Query(..., description="Target URL to fetch favicon info for")):
    """
    Returns high-res favicon URL and its dominant color.
    """
    from lib.favicon import get_favicon_info
    info = await get_favicon_info(url)
    return info
