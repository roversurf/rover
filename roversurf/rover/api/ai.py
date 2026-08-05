import os
import re
import asyncio
import datetime
import json
import aiohttp
import urllib.parse
from dotenv import load_dotenv
from lib.db import get_db_connection
from lib.search_engine import search_pages

load_dotenv(override=True)

# --- Configuration Loading ---
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "configs", "api.config")
try:
    with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
        _API_CONFIG = json.load(f)
except Exception:
    _API_CONFIG = {}

AI_MAX_TOKENS_ENABLED = _API_CONFIG.get("ai", {}).get("max_tokens_enabled", False)
AI_MAX_TOKENS_VAL = 8192

AI_API_KEY = os.getenv("AI_API_KEY")
AI_URL     = os.getenv("AI_URL", "https://api.groq.com/openai/v1/chat/completions")
AI_MODEL   = os.getenv("AI_MODEL", "llama-3.3-70b-versatile")
CACHE_TTL_HOURS = int(os.getenv("AI_CACHE_TTL_HOURS", "720"))

SECONDARY_AI_API_KEY = os.getenv("SECONDARY_AI_API_KEY", AI_API_KEY)
SECONDARY_AI_URL     = os.getenv("SECONDARY_AI_URL", "https://openrouter.ai/api/v1/chat/completions")
SECONDARY_AI_MODEL   = os.getenv("SECONDARY_AI_MODEL", "anthropic/claude-3-haiku:beta")

def _get_auth_prefix(key: str) -> str:
    # Logic to support both 'Key' (Fal) and 'Bearer' (Others) without explicit naming
    return "Key" if (key and ":" in key and len(key) > 40) else "Bearer"

def _is_prompt_style(url: str) -> bool:
    # Logic to detect if we should use 'prompt' instead of 'messages' format
    return "fal.run" in url or "/any-llm" in url

def _secondary_headers() -> dict:
    if not SECONDARY_AI_API_KEY:
        raise ValueError("SECONDARY_AI_API_KEY environment variable is not set")
    return {
        "Authorization": f"{_get_auth_prefix(SECONDARY_AI_API_KEY)} {SECONDARY_AI_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://rover.com",
        "X-Title": "Rover Search"
    }

async def _ensure_ai_table():
    async with get_db_connection() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS ai_cache (
                query text PRIMARY KEY,
                response text NOT NULL,
                created_at timestamp DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS paa_rich_cache_v8 (
                question text PRIMARY KEY,
                overview text NOT NULL,
                sources jsonb NOT NULL,
                created_at timestamp DEFAULT now()
            );
            CREATE TABLE IF NOT EXISTS paa_questions_cache_v8 (
                query text PRIMARY KEY,
                data jsonb NOT NULL,
                created_at timestamp DEFAULT now()
            );
        """)

def _build_system() -> str:
    today = datetime.date.today().strftime("%B %d, %Y")
    return (
        f"You are Commandra, a highly intelligent and fluent AI. Today: {today}.\n"
        "CORE DIRECTIVES:\n"
        "- Respond strictly in the SAME LANGUAGE as the user's input.\n"
        "- Provide detailed, accurate, and naturally flowing answers.\n"
        "- Maintain a sharp, professional tone but be helpful and comprehensive.\n"
        "- Use Markdown for structure (bolding, lists, headers).\n"
        "- Do not explain your own identity unless asked. Just jump into the answer."
    )

def _headers() -> dict:
    if not AI_API_KEY:
        raise ValueError("AI_API_KEY environment variable is not set")
    return {
        "Authorization": f"{_get_auth_prefix(AI_API_KEY)} {AI_API_KEY}",
        "Content-Type": "application/json",
    }

def _payload(query: str, stream: bool) -> dict:
    if _is_prompt_style(AI_URL):
        p = {
            "model": AI_MODEL,
            "prompt": f"{_build_system()}\n\nUser: {query}",
        }
    else:
        p = {
            "model": AI_MODEL,
            "messages": [
                {"role": "system", "content": _build_system()},
                {"role": "user",   "content": query},
            ],
            "temperature": 0.6,
            "stream": stream,
        }
    if AI_MAX_TOKENS_ENABLED:
        p["max_tokens"] = AI_MAX_TOKENS_VAL
    return p

def _payload_secondary(query: str, stream: bool) -> dict:
    if _is_prompt_style(SECONDARY_AI_URL):
        p = {
            "model": SECONDARY_AI_MODEL,
            "prompt": f"{_build_system()}\n\nUser: {query}",
        }
    else:
        p = {
            "model": SECONDARY_AI_MODEL,
            "messages": [
                {"role": "system", "content": _build_system()},
                {"role": "user",   "content": query},
            ],
            "temperature": 0.6,
            "stream": stream,
        }
    if AI_MAX_TOKENS_ENABLED:
        p["max_tokens"] = AI_MAX_TOKENS_VAL
    return p



def _extract_json(text: str):
    if not text:
        return None
    raw = text.strip()
    try:
        # Handle Fal/OpenAI markdown code blocks first
        clean = raw
        if "```json" in clean: clean = clean.split("```json")[-1].split("```")[0]
        elif "```" in clean: clean = clean.split("```")[-1].split("```")[0]
        return json.loads(clean.strip())
    except:
        try:
            # Fallback to finding object/array boundaries
            start_obj = raw.find("{")
            end_obj = raw.rfind("}")
            start_arr = raw.find("[")
            end_arr = raw.rfind("]")
            
            candidates = []
            if start_obj != -1 and end_obj != -1:
                candidates.append(raw[start_obj:end_obj+1])
            if start_arr != -1 and end_arr != -1:
                candidates.append(raw[start_arr:end_arr+1])
                
            for cand in sorted(candidates, key=len, reverse=True):
                try:
                    return json.loads(cand)
                except: continue
        except: pass
    return None

def _normalize_snippet(text: str, limit: int = 380) -> str:
    if not text:
        return ""
    
    # Step 203: Remove everything before the first '|' if it exists
    if '|' in text:
        text = text.split('|', 1)[1].strip()

    nav_purge = r'Skip to content|Navigation|Menu|Toggle|Sign in|Appearance settings|Docs|Changelog|Feedback|Cookie|Privacy|Platform|CODE CREATION|Copilot|Pricing|Solutions|Enterprises|Startups|Nonprofits'
    cleaned = re.sub(nav_purge, ' ', text, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[:limit].rstrip()
    return cleaned

async def _build_sources_for_question(question: str, limit: int = 3):
    es_res = await search_pages(query=question, offset=0, size=max(5, limit))
    page_ids = [hit.get("page_id") for hit in es_res.get("hits", []) if hit.get("page_id")]
    if not page_ids:
        return []
    async with get_db_connection() as conn:
        rows = await conn.fetch("SELECT url, title, content FROM pages WHERE id = ANY($1::int[])", page_ids)
    sources = []
    for r in rows[:limit]:
        url = r["url"]
        domain = urllib.parse.urlparse(url).netloc.lower()
        snippet = _normalize_snippet((r["content"] or "")[:1200])
        sources.append({
            "url": url,
            "title": r["title"],
            "domain": domain,
            "snippet": snippet
        })
    return sources

async def _get_cached_response(query: str) -> str:
    await _ensure_ai_table()
    cache_key = query.strip().lower()
    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            f"SELECT response FROM ai_cache WHERE query = $1 AND created_at > now() - interval '{CACHE_TTL_HOURS} hours'",
            cache_key
        )
        return row["response"] if row else None

async def _save_cache(query: str, response: str):
    cache_key = query.strip().lower()
    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO ai_cache (query, response, created_at)
            VALUES ($1, $2, now())
            ON CONFLICT (query) DO UPDATE SET response = EXCLUDED.response, created_at = EXCLUDED.created_at
        """, cache_key, response)

async def generate_ai_response(query: str) -> str:
    cached = await _get_cached_response(query)
    if cached: return cached

    async with aiohttp.ClientSession() as session:
        async with session.post(AI_URL, headers=_headers(), json=_payload(query, False)) as resp:
            if resp.status != 200:
                return f"Error: AI API returned {resp.status}"
            data = await resp.json()
            # Support both OpenAI (choices) and Fal (output)
            response_text = data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content")
            if response_text:
                await _save_cache(query, response_text)
            return response_text or "No response received."

async def generate_ai_response_stream(query: str):
    cached = await _get_cached_response(query)
    if cached:
        yield cached
        return

    full_response = ""
    async with aiohttp.ClientSession() as session:
        try:
            p = _payload(query, True)
            is_prompt = _is_prompt_style(AI_URL)
            p_sec = _payload_secondary(query, True)
            is_prompt_sec = _is_prompt_style(SECONDARY_AI_URL)
            print(f"[Primary AI] URL: {AI_URL} | Payload: {json.dumps(p)}")
            async with session.post(AI_URL, headers=_headers(), json=p) as resp:
                print(f"[Primary AI] Status: {resp.status}")
                if resp.status != 200:
                    print(f"[Fallback AI] URL: {SECONDARY_AI_URL} | Payload: {json.dumps(p_sec)}")
                    async with session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=p_sec) as fallback_resp:
                        print(f"[Fallback AI] Status: {fallback_resp.status}")
                        if fallback_resp.status != 200:
                            err = await fallback_resp.text()
                            print(f"[Fallback AI] Error Body: {err}")
                            yield f"Error: AI API returned status {fallback_resp.status}"
                            return
                        
                        if is_prompt_sec:
                            data = await fallback_resp.json()
                            print(f"[Fallback AI] Fal Response: {json.dumps(data)}")
                            full_response = data.get("output") or ""
                            # Simulate stream for Fal
                            for word in full_response.split(' '):
                                yield word + " "
                                await asyncio.sleep(0.02)
                        else:
                            async for line_payload in fallback_resp.content:
                                line = line_payload.decode("utf-8").strip()
                                if not line.startswith("data:"): continue
                                data_str = line[5:].strip()
                                if data_str == "[DONE]": break
                                try:
                                    chunk = json.loads(data_str)
                                    token = chunk["choices"][0]["delta"].get("content", "")
                                    if token:
                                        full_response += token
                                        yield token
                                except: continue
                    return

                if is_prompt:
                    data = await resp.json()
                    full_response = data.get("output") or ""
                    for word in full_response.split(' '):
                        yield word + " "
                        await asyncio.sleep(0.01)
                else:
                    async for line_payload in resp.content:
                        line = line_payload.decode("utf-8").strip()
                        if not line.startswith("data:"): continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]": break
                        try:
                            chunk = json.loads(data_str)
                            token = chunk["choices"][0]["delta"].get("content", "")
                            if token:
                                full_response += token
                                yield token
                        except: continue
        except Exception as e:
            yield f"Error: Request failed - {str(e)}"
    
    if full_response:
        await _save_cache(query, full_response)

async def generate_rich_paa_answer_stream(question: str):
    await _ensure_ai_table()
    cache_key = question.strip().lower()

    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            "SELECT overview, sources FROM paa_rich_cache_v8 WHERE question = $1",
            cache_key
        )
        if row:
            sources = json.loads(row["sources"])
            yield json.dumps({"type": "sources", "data": sources}) + "\n"
            overview = row["overview"]
            yield json.dumps({"type": "token", "data": overview}) + "\n"
            return

    es_res = await search_pages(query=question, offset=0, size=5)
    page_ids = [hit.get("page_id") for hit in es_res.get("hits", []) if hit.get("page_id")]
    
    docs = []
    if page_ids:
        async with get_db_connection() as conn:
            rows = await conn.fetch("SELECT url, title, content FROM pages WHERE id = ANY($1::int[])", page_ids)
            docs = [{"url": r["url"], "title": r["title"], "content": r["content"][:3000]} for r in rows]

    initial_sources = []
    for d in docs[:3]:
        domain = urllib.parse.urlparse(d["url"]).netloc.lower()
        # Step 203: Clean text before '|' and avoid UI garbage
        raw_content = d["content"] or ""
        snippet = _normalize_snippet(raw_content, limit=400)
        
        initial_sources.append({
            "url": d["url"],
            "title": d["title"],
            "domain": domain,
            "snippet": snippet
        })

    yield json.dumps({"type": "sources", "data": initial_sources}) + "\n"

    system_overview = (
        f"{_build_system()}\n"
        "STRICT CONTENT RULES:\n"
        "- Provide a **DETAILED and COMPREHENSIVE** explanation.\n"
        "- Target length: **50 to 80 words**.\n"
        "- Do NOT give short or trivial 1-2 sentence answers.\n"
        "- Explain the 'why' and 'how' in addition to the 'what'.\n"
        "- Use **Markdown** (bolding key terms, lists if appropriate).\n"
        "- NO HEADERS (=== or --- or ### Overview).\n"
    )

    payload_overview = {
        "model": AI_MODEL,
        "temperature": 0.6,
        "stream": True,
    }
    if _is_prompt_style(AI_URL):
        payload_overview["prompt"] = f"{system_overview}\n\nProvide a detailed, expert-level overview (50-80 words): {question}"
    else:
        payload_overview["messages"] = [
            {"role": "system", "content": system_overview},
            {"role": "user", "content": f"Provide a detailed, expert-level overview (50-80 words): {question}"}
        ]
    if AI_MAX_TOKENS_ENABLED: payload_overview["max_tokens"] = AI_MAX_TOKENS_VAL

    full_overview = ""
    async with aiohttp.ClientSession() as session:
        try:
            print(f"[Rich PAA] URL: {AI_URL} | Payload: {json.dumps(payload_overview)}")
            async with session.post(AI_URL, headers=_headers(), json=payload_overview) as resp:
                target_resp = resp
                print(f"[Rich PAA] Primary Status: {resp.status}")
                if target_resp.status != 200:
                    payload_secondary = {
                        "model": SECONDARY_AI_MODEL,
                        "temperature": 0.6,
                        "stream": True,
                    }
                    if _is_prompt_style(SECONDARY_AI_URL):
                        payload_secondary["prompt"] = f"{system_overview}\n\nProvide a detailed, expert-level overview (50-80 words): {question}"
                    else:
                        payload_secondary["messages"] = [
                            {"role": "system", "content": system_overview},
                            {"role": "user", "content": f"Provide a detailed, expert-level overview (50-80 words): {question}"}
                        ]
                    if AI_MAX_TOKENS_ENABLED: payload_secondary["max_tokens"] = AI_MAX_TOKENS_VAL
                    print(f"[Rich PAA] Fallback URL: {SECONDARY_AI_URL} | Payload: {json.dumps(payload_secondary)}")
                    target_resp = await session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=payload_secondary)
                    print(f"[Rich PAA] Fallback Status: {target_resp.status}")
                
                if target_resp.status == 200:
                    if _is_prompt_style(str(target_resp.url)):
                        data = await target_resp.json()
                        print(f"[Rich PAA] Fal Response: {json.dumps(data)}")
                        full_overview = data.get("output") or ""
                        for word in full_overview.split(' '):
                            yield json.dumps({"type": "token", "data": word + " "}) + "\n"
                            await asyncio.sleep(0.01)
                    else:
                        async for line_bytes in target_resp.content:
                            line = line_bytes.decode("utf-8").strip()
                            if not line.startswith("data:"): continue
                            data_str = line[5:].strip()
                            if data_str == "[DONE]": break
                            try:
                                chunk = json.loads(data_str)
                                token = chunk["choices"][0]["delta"].get("content", "")
                                if token:
                                    full_overview += token
                                    yield json.dumps({"type": "token", "data": token}) + "\n"
                            except: continue

            # Final check: if still empty, try one last non-stream fallback
            if not full_overview.strip():
                payload_final = {
                    "model": SECONDARY_AI_MODEL,
                    "messages": [
                        {"role": "system", "content": system_overview},
                        {"role": "user", "content": f"Provide a detailed, expert-level overview (50-80 words): {question}"}
                    ],
                    "temperature": 0.4,
                    "max_tokens": 500,
                }
                async with session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=payload_final) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        full_overview = data["choices"][0]["message"]["content"] or ""
                        if full_overview:
                            for word in full_overview.split(' '):
                                yield json.dumps({"type": "token", "data": word + " "}) + "\n"
        except Exception as e:
            print(f"[Rich Overview Error] {e}")
            pass

        snippet_context = "\n".join([f"S{i+1}: {s['snippet']}" for i, s in enumerate(initial_sources)])
        clean_prompt = (
            "TASK: Extract a high-quality, informative snippet (approx 250-350 characters) from each source context. \n"
            "CRITICAL: If the beginning of the text contains navigation links, titles, or 'Skip to content', SKIP THEM. \n"
            "JUMP TO THE MEAT: Find the core descriptive and informative information wherever it is (start, middle, or end) and extract it.\n"
            "STRICTLY DELETE every single word related to: Newsletter, Donate, About, Search, Login, Menu, Buttons, or UI elements.\n"
            "Return ONLY a JSON list of 3 strings. Each string must be the actual content part.\n"
            f"Context:\n{snippet_context}"
        )
        
        clean_payload = {
            "model": SECONDARY_AI_MODEL,
            "temperature": 0.3,
        }
        if _is_prompt_style(SECONDARY_AI_URL):
            clean_payload["prompt"] = clean_prompt
        else:
            clean_payload["messages"] = [{"role": "user", "content": clean_prompt}]
            clean_payload["response_format"] = {"type": "json_object"}
            
        if AI_MAX_TOKENS_ENABLED: clean_payload["max_tokens"] = AI_MAX_TOKENS_VAL

        cleaned_sources = initial_sources
        print(f"[Snippet Clean] URL: {SECONDARY_AI_URL} | Payload: {json.dumps(clean_payload)}")
        async with session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=clean_payload) as resp:
            print(f"[Snippet Clean] Status: {resp.status}")
            if resp.status == 200:
                data = await resp.json(content_type=None)
                print(f"[Snippet Clean] Response: {json.dumps(data)}")
                raw = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                try:
                    parsed = _extract_json(raw)
                    if isinstance(parsed, dict):
                        vals = list(parsed.values())
                        cleaned_list = vals[0] if vals and isinstance(vals[0], list) else []
                    else: cleaned_list = parsed if isinstance(parsed, list) else []
                    
                    for i, clean_text in enumerate(cleaned_list[:3]):
                        t = clean_text.strip().strip('"').strip('.').strip()
                        if t:
                            # Step 372: Find the EXACT match in the original content to avoid AI typos
                            source_content = initial_sources[i]["snippet"] # Use snippet as fallback content if docs not available
                            original_idx = source_content.lower().find(t.lower())
                            if original_idx != -1:
                                exact_match = source_content[original_idx:original_idx+len(t)]
                                cleaned_sources[i]["snippet"] = exact_match
                            else:
                                # Fallback to cleaned but literal
                                cleaned_sources[i]["snippet"] = t
                except Exception as e:
                    print(f"[Snippet Clean Parse Error] {e}")
                    pass

    yield json.dumps({"type": "final_sources", "data": cleaned_sources}) + "\n"

    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO paa_rich_cache_v8 (question, overview, sources, created_at)
            VALUES ($1, $2, $3, now())
            ON CONFLICT (question) DO UPDATE SET overview = EXCLUDED.overview, sources = EXCLUDED.sources, created_at = EXCLUDED.created_at
        """, cache_key, full_overview, json.dumps(cleaned_sources))

async def generate_rich_paa_answer(question: str):
    gen = generate_rich_paa_answer_stream(question)
    last_overview = ""
    last_sources = []
    async for line in gen:
        data = json.loads(line)
        if data["type"] == "token": last_overview += data["data"]
        elif data["type"] == "final_sources": last_sources = data["data"]
        elif data["type"] == "sources" and not last_sources: last_sources = data["data"]
    return {"overview": last_overview, "sources": last_sources}


async def _clean_single_answer(session: aiohttp.ClientSession, item: dict) -> dict:
    """Uses secondary AI to strip navigation and generic UI text from a single PAA answer."""
    try:
        raw_text = item.get('answer', '')
        
        # Strip common nav patterns: "new | past | comments | ask | show | jobs | submit login"
        raw_text = re.sub(r'(?i)\b(new|past|comments|ask|show|jobs|submit|login|signup|sign up|sign in|register|subscribe|donate|search|menu|navigation|skip to (main )?content|advertisement|cookie|newsletter)\s*[|/]\s*', '', raw_text)
        raw_text = re.sub(r'(?i)[|/]\s*(new|past|comments|ask|show|jobs|submit|login|signup|sign up|register|subscribe|donate|search|menu)\b', '', raw_text)
        
        # Strip "Site Name | ...", "Site Name - ...", "... | Site Name"
        raw_text = re.sub(r'(?i)^[A-Z][a-zA-Z0-9\s&\']{1,30}\s*[|:~-]\s*', '', raw_text)
        raw_text = re.sub(r'(?i)\s*[|~-]\s*[A-Z][a-zA-Z0-9\s&\']{1,30}\s*$', '', raw_text)
        
        # Remove common footer/header phrases
        raw_text = re.sub(r'(?i)(Skip to main content|Menu|SECURITY|POLITICS|THE BIG STORY|BUSINESS|SCIENCE|CULTURE|REVIEWS|Account|Newsletters|Best Samsung|Save Story)\s*', '', raw_text)
        
        # Strip trailing/leading site names and domains
        raw_text = re.sub(r'(?i)\s*[-|\u2022:~]\s*[a-z0-9\s&\']+(\.(?:com|org|net|io|co|us|uk|de|tr|info|edu))?\s*$', '', raw_text)
        raw_text = re.sub(r'(?i)^\s*[a-z0-9\s&\']+(\.(?:com|org|net|io|co|us|uk|de|tr|info|edu))?\s*[-|:~]\s*', '', raw_text)
        
        # Remove explicitly any words before a pipe or after a pipe that look like titles
        if '|' in raw_text:
            parts = [p.strip() for p in raw_text.split('|')]
            # Usually the longest part is the actual content
            raw_text = max(parts, key=len)
            
        if '\u25bc' in raw_text: raw_text = raw_text.split('\u25bc')[-1].strip()
        if '...' in raw_text: raw_text = raw_text.split('...')[0].strip() + "..."
        
        # Strip URLs
        raw_text = re.sub(r'(?i)https?://\S+', '', raw_text)
        raw_text = re.sub(r'(?i)www\.\S+', '', raw_text)
        
        # Remove repeated whitespace and trim
        raw_text = re.sub(r'\s+', ' ', raw_text).strip()
        
        # If after cleaning the text is too short, return original
        if len(raw_text) < 20:
            return item
        
        prompt = (
            f"Extract ONLY the core answer from this text. You must STRICTLY REMOVE any and all website names, brand names, or domain titles (like 'Wikipedia', 'Healthline', 'Example.com', 'Forbes').\n"
            f"If the text is 'According to Forbes, the sky is blue', you must return 'The sky is blue.'\n\n"
            f"Q: {item.get('question')}\n"
            f"T: {raw_text[:800]}\n\n"
            "Return ONLY the pure fact/answer. NO site titles. 40-280 chars."
        )
        
        if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
        
        async with session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=payload, timeout=aiohttp.ClientTimeout(total=5)) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                ans = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                if ans and len(ans) >= 30: 
                    return {**item, "answer": ans}
        return item
    except: 
        return item

async def clean_snippet_stream(text: str):
    """Stream cleaned snippet using secondary AI"""
    prompt = f"""You are an expert context cleaner. Extract only the main answer from the following text.
Remove any navigation menus, 'Subscribe', 'Donate', 'Search', or unrelated UI text.
Keep only the relevant information answering a question.
Do NOT add any intro/outro or explanations.

Text:
{text}"""
    
    payload = _payload_secondary(prompt, stream=True)
    payload["temperature"] = 0.1
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=payload) as resp:
                if resp.status != 200:
                    yield json.dumps({"type": "error", "message": "Secondary AI Error"}) + "\n"
                    return
                async for line in resp.content:
                    line = line.decode('utf-8').strip()
                    if line.startswith("data: ") and line != "data: [DONE]":
                        try:
                            data = json.loads(line[6:])
                            token = data['choices'][0]['delta'].get('content', '')
                            if token:
                                yield json.dumps({"type": "token", "data": token}) + "\n"
                        except:
                            pass
    except Exception as e:
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"

async def generate_related_questions_stream(query: str):
    """
    Optimized PAA stream: Stage 0 (Cache), Stage 1 (ES Heuristics), Stage 2 (Parallel AI).
    """
    await _ensure_ai_table()
    cache_key = query.strip().lower()

    try:
        # Stage 0: Cache Check (Instant)
        async with get_db_connection() as conn:
            row = await conn.fetchrow("SELECT data FROM paa_questions_cache_v8 WHERE query = $1", cache_key)
            if row:
                cached_data = json.loads(row["data"])
                yield json.dumps({"type": "initial", "data": cached_data}) + "\n"
                return

        # Stage 1: Load Search Results & Heuristics (Pre-AI)
        from lib.search_engine import search_pages
        search_results = await search_pages(query, size=15)
        hits = search_results.get("hits", [])
        
        # Heuristic extraction of questions from snippets
        heuristic_questions = []
        seen_questions = set()
        for hit in hits:
            snippet = hit.get("snippet", "")
            # Find sentences ending with ?
            potential = re.findall(r'([^.!?]{10,}\?)', snippet)
            for q in potential:
                clean_q = q.strip()
                if 15 < len(clean_q) < 100 and clean_q not in seen_questions:
                    heuristic_questions.append({
                        "question": clean_q,
                        "answer": _normalize_snippet(snippet, limit=280),
                        "url": hit.get("url"),
                        "title": hit.get("title")
                    })
                    seen_questions.add(clean_q)
            if len(heuristic_questions) >= 4: break

        # If heuristics failed or too few, use Titles/Templates to fill up to 4 (Instant Start)
        if len(heuristic_questions) < 4:
            for hit in hits:
                if len(heuristic_questions) >= 4: break
                title = hit.get("title", "").split('|')[0].split('-')[0].strip()
                if not title or len(title) < 5: continue
                # Simple Template Questions
                templates = [f"{title}?", f"About {title}?", f"{title} details?"]
                for t_q in templates:
                    if t_q not in seen_questions:
                        heuristic_questions.append({
                            "question": t_q,
                            "answer": _normalize_snippet(hit.get("snippet", ""), limit=280),
                            "url": hit.get("url"),
                            "title": hit.get("title")
                        })
                        seen_questions.add(t_q)
                        break

        # Yield heuristic questions IMMEDIATELY to kill the skeleton
        if heuristic_questions:
            yield json.dumps({"type": "initial", "data": heuristic_questions}) + "\n"
        else:
            # Absolute fallback: use the query itself
            yield json.dumps({"type": "initial", "data": [{"question": f"More about {query}?", "answer": "", "url": "", "title": ""}]}) + "\n"

        # Stage 2: Call AI for the target 8 questions
        contexts = "\n".join([f"Source: {r['url']}\nTitle: {r['title']}\nSnippet: {r['snippet']}" for r in hits[:10]])
        prompt = (
            f"Generate 8 specific 'People Also Ask' questions for: {query}\n"
            f"Contexts:\n{contexts}\n\n"
            "Return ONLY a JSON list of 8 strings."
        )
        
        payload = { "model": AI_MODEL, "temperature": 0.4 }
        if _is_prompt_style(AI_URL): payload["prompt"] = prompt
        else:
            payload["messages"] = [{"role": "user", "content": prompt}]
            payload["response_format"] = {"type": "json_object"}
        if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL

        ai_questions = []
        async with aiohttp.ClientSession() as session:
            async with session.post(AI_URL, headers=_headers(), json=payload) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    raw = data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content")
                    parsed = _extract_json(raw)
                    ai_questions = list(parsed.values())[0] if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
                    ai_questions = ai_questions[:8]
                    # Yield AI questions immediately so UI can pre-fill skeletons with titles
                    yield json.dumps({"type": "initial_ai", "data": ai_questions}) + "\n"

        if not ai_questions and heuristic_questions:
            return

        # Stage 3: Parallel Per-Item Processing
        final_results = []
        used_urls = set()

        async def _process_item(q_text: str):
            item = {"question": q_text, "answer": "", "url": "", "title": ""}
            try:
                q_res = await search_pages(q_text, size=3)
                q_hits = q_res.get("hits", [])
                chosen_hit = None
                for h in q_hits:
                    if h["url"] not in used_urls:
                        chosen_hit = h; used_urls.add(h["url"]); break
                if not chosen_hit and q_hits: chosen_hit = q_hits[0]
                if chosen_hit:
                    item["url"] = chosen_hit["url"]; item["title"] = chosen_hit["title"]
                    item["answer"] = _normalize_snippet(chosen_hit["snippet"], limit=280)
                return item
            except: return item

        tasks = [asyncio.create_task(_process_item(q)) for q in ai_questions]
        
        # Yield each item as it completes
        for task in asyncio.as_completed(tasks):
            res_item = await task
            final_results.append(res_item)
            yield json.dumps({"type": "item_update", "data": res_item}) + "\n"

        # Stage 4: Cache the final 8
        if final_results:
            async with get_db_connection() as conn:
                await conn.execute(
                    "INSERT INTO paa_questions_cache_v8 (query, data) VALUES ($1, $2) ON CONFLICT (query) DO UPDATE SET data = EXCLUDED.data",
                    cache_key, json.dumps(final_results)
                )
            yield json.dumps({"type": "update", "data": final_results}) + "\n"

    except Exception as e:
        print(f"[PAA Optimized Error] {e}")
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"

    except Exception as e:
        print(f"[PAA Stream Error] {e}")
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"

async def generate_related_searches_stream(query: str):
    """Generate 8 related search terms (Streaming NDJSON)"""
    prompt = f"Generate 8 short related search terms for: {query}. Return ONLY a JSON list of strings."
    payload = {
        "model": AI_MODEL,
        "temperature": 0.4,
    }
    if _is_prompt_style(AI_URL):
        payload["prompt"] = prompt
    else:
        payload["messages"] = [{"role": "user", "content": prompt}]
        payload["response_format"] = {"type": "json_object"}
    if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
    try:
        async with aiohttp.ClientSession() as session:
            print(f"[Related Searches] URL: {AI_URL} | Payload: {json.dumps(payload)}")
            async with session.post(AI_URL, headers=_headers(), json=payload) as resp:
                print(f"[Related Searches] Status: {resp.status}")
                if resp.status == 200:
                    data = await resp.json()
                    print(f"[Related Searches] Response: {json.dumps(data)}")
                    raw = data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content")
                    parsed = _extract_json(raw)
                    terms = list(parsed.values())[0] if isinstance(parsed, dict) else parsed
                    yield json.dumps({"type": "initial", "data": terms[:8]}) + "\n"
    except Exception as e:
        print(f"[Related Searches Error] {e}")
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"

async def generate_recursive_questions(url: str, context: str, query: str):
    prompt = (
        f"Based on the following context from '{url}', generate 8 unique, high-quality, and curious questions that a user might ask next.\n"
        f"Search query: {query}\n"
        f"Context: {context[:2000]}\n"
        "For each question, provide a 1-sentence concise answer.\n"
        "Return ONLY a JSON list of objects: [{\"question\": \"...\", \"answer\": \"...\", \"url\": \"...\"}]"
    )
    
    payload = {
        "model": AI_MODEL,
        "temperature": 0.7,
    }
    if _is_prompt_style(AI_URL):
        payload["prompt"] = prompt
    else:
        payload["messages"] = [{"role": "user", "content": prompt}]
        payload["response_format"] = {"type": "json_object"}
    if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
    
    try:
        async with aiohttp.ClientSession() as session:
            print(f"[Recursive Questions] URL: {AI_URL} | Payload: {json.dumps(payload)}")
            async with session.post(AI_URL, headers=_headers(), json=payload) as resp:
                target_resp = resp
                print(f"[Recursive Questions] Primary Status: {resp.status}")
                if resp.status != 200:
                    payload_secondary = {
                        "model": SECONDARY_AI_MODEL,
                        "temperature": 0.7,
                    }
                    if _is_prompt_style(SECONDARY_AI_URL):
                        payload_secondary["prompt"] = prompt + " Return the data in JSON format."
                    else:
                        payload_secondary["messages"] = [{"role": "user", "content": prompt + " Return the data in JSON format."}]
                    
                    print(f"[Recursive Questions] Fallback URL: {SECONDARY_AI_URL} | Payload: {json.dumps(payload_secondary)}")
                    target_resp = await session.post(SECONDARY_AI_URL, headers=_secondary_headers(), json=payload_secondary)
                    print(f"[Recursive Questions] Fallback Status: {target_resp.status}")

                if target_resp.status == 200:
                    data = await target_resp.json()
                    print(f"[Recursive Questions] Response: {json.dumps(data)}")
                    raw = data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content")
                    parsed = _extract_json(raw)
                    items = list(parsed.values())[0] if isinstance(parsed, dict) else parsed
                    # Ensure url is injected if missing
                    for item in items:
                        if not item.get("url"): item["url"] = url
                    return items
    except: pass
    return []
