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

load_dotenv()  # real environment variables win over .env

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
        "- Keep responses SHORT and CONCISE (2-4 paragraphs maximum).\n"
        "- Write in natural, flowing prose. NO tables, NO structured lists with labels.\n"
        "- NEVER use headers (###, ==, --). Just write paragraphs.\n"
        "- NO <br> tags, NO horizontal lines (---, ===).\n"
        "- Keep text LEFT-ALIGNED. Write like a conversation, not a document.\n"
        "- Use **bold** only for emphasis, not for creating fake tables.\n"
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

AI_CACHE_VERSION = "v4:"  # v4 = relevant results + page text, concrete facts


async def _get_cached_response(query: str) -> str:
    await _ensure_ai_table()
    cache_key = AI_CACHE_VERSION + query.strip().lower()
    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            f"SELECT response FROM ai_cache WHERE query = $1 AND created_at > now() - interval '{CACHE_TTL_HOURS} hours'",
            cache_key
        )
        return row["response"] if row else None

async def _save_cache(query: str, response: str):
    cache_key = AI_CACHE_VERSION + query.strip().lower()
    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO ai_cache (query, response, created_at)
            VALUES ($1, $2, now())
            ON CONFLICT (query) DO UPDATE SET response = EXCLUDED.response, created_at = EXCLUDED.created_at
        """, cache_key, response)

def _commandra_messages(query: str, results: list | None = None, lang: str | None = None,
                        pages: dict | None = None) -> list[dict]:
    language = _lang_name(lang)
    lang_rule = (f"\nWrite the whole answer in {language} (the reader's interface language), "
                 f"even if the query or the sources are in another language.") if language else ""
    if not results:
        return [{"role": "system", "content": _build_system() + lang_rule}, {"role": "user", "content": query}]
    pages = pages or {}
    context = "\n".join(
        f"[{i + 1}] {r.get('title')} ({r.get('url')}): {r.get('snippet')}"
        + (f"\n    Page text: {pages[r.get('url')]}" if pages.get(r.get('url')) else "")
        for i, r in enumerate(results[:8]))
    system = (_build_system() + "\nYou write the short summary shown above web search results.\n"
              "RULES:\n- Use ONLY facts stated in the search results below. Never add facts from memory.\n"
              "- If the query names a person, company, product or site, summarise what the results say about it: "
              "who/what it is, roles, companies, products, projects, places, dates. Be concrete. Do not explain what "
              "the words or names mean unless the results do.\n"
              "- Ignore site boilerplate: member counts of a platform, 'view profile', cookie or sign-in text.\n"
              "- 3 to 5 sentences. Prefer details from 'Page text' over short snippets.\n"
              "- If the results contain nothing useful about the query, reply with exactly NO_ANSWER and nothing else.\n"
              "- No greetings, no questions back to the user, no disclaimers." + lang_rule +
              "\n\nSearch results:\n" + context)
    return [{"role": "system", "content": system}, {"role": "user", "content": query}]


_NO_SUMMARY = {"sa", "as", "selam", "merhaba", "slm", "mrb", "hi", "hello", "hey", "naber", "nbr", "test", "deneme"}


async def _summary_context(query: str, region: str | None = None) -> tuple[str, list]:
    """The (possibly auto-corrected) query and its cached results; waits briefly on a
    first search, because this request runs in parallel with the search itself."""
    last: tuple[str, list] = (query, [])
    for i in range(28):  # up to ~7 s: a first (or repaired) search can take that long, and guessing is worse
        web = await _web_entry(query, region, fresh=i > 0)
        if web and web.get("redirect"):
            fixed = await _web_entry(web["redirect"], region, fresh=i > 0)
            if fixed and fixed.get("results"):
                last = (web["redirect"], fixed["results"])
        elif web and web.get("results"):
            last = (query, web["results"])
        # A cached entry with nothing about the query is usually being replaced right
        # now by the search that just ran (Brave / Google fallback): wait for it.
        if last[1] and _relevant_results(last[0], last[1]):
            return last
        await asyncio.sleep(0.25)
    return last


def _relevant_results(query: str, results: list) -> list:
    """Results about the query (all its words for 1-2 word subjects), the only
    ones the summary is written from. "kimdir/nedir" don't count as subject words."""
    from metasearch.live import query_tokens
    toks = query_tokens(query)
    if not toks:
        return results[:8]
    need = len(toks) if len(toks) <= 2 else max(2, round(len(toks) * 0.75))
    out = [r for r in results
           if sum(1 for t in toks if t in _fold_text(f"{r.get('title')} {r.get('snippet')} {r.get('url')}").replace(" ", "")) >= need]
    return out[:8]


_NO_FETCH = ("linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com", "youtube.com")


async def _page_texts(results: list, budget: float = 2.0) -> dict:
    """Readable text of the top pages (meta description + first paragraphs), so the
    summary can say what a page actually says, not just its 160-character snippet."""
    import httpx
    from bs4 import BeautifulSoup

    def extract(html: str) -> str:
        soup = BeautifulSoup(html[:500_000], "lxml")
        meta = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
        parts = [meta.get("content", "").strip()] if meta and meta.get("content") else []
        for bad in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
            bad.decompose()
        for el in soup.find_all(["h1", "h2", "p", "li"])[:60]:
            t = re.sub(r"\s+", " ", el.get_text(" ", strip=True))
            if 25 <= len(t) <= 400 and "cookie" not in t.lower():
                parts.append(t)
            if sum(len(x) for x in parts) > 1200:
                break
        return " ".join(parts)[:1400]

    async def one(client, r):
        url = r.get("url") or ""
        if any(h in url for h in _NO_FETCH):
            return url, ""
        try:
            resp = await client.get(url)
            if resp.status_code == 200 and "html" in resp.headers.get("content-type", ""):
                return url, await asyncio.to_thread(extract, resp.text)
        except Exception:
            pass
        return url, ""

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(budget, connect=1.0), follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                                            "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
                                              "Accept-Language": "tr,en;q=0.8"}) as client:
            pairs = await asyncio.wait_for(asyncio.gather(*[one(client, r) for r in results[:3]]), budget + 0.5)
        return {u: t for u, t in pairs if t}
    except Exception:
        return {}


def _fold_text(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", (t or "").lower().replace("ı", "i"))
    return "".join(c for c in t if not unicodedata.combining(c))


async def generate_ai_response(query: str) -> str:
    cached = await _get_cached_response(query)
    if cached:
        return cached
    from lib import llm
    text = await llm.chat(_commandra_messages(query), temperature=0.6)
    if text:
        await _save_cache(query, text)
    return text or ""


_REFUSAL = {
    "tr": "Bu konuda yardımcı olamıyorum. Başka bir şey sormak istersen buradayım.",
    "en": "I can't help with that. If there's something else you'd like to ask, I'm here.",
    "de": "Dabei kann ich nicht helfen. Wenn du etwas anderes fragen möchtest, bin ich da.",
    "fr": "Je ne peux pas t'aider avec ça. Si tu veux demander autre chose, je suis là.",
    "es": "No puedo ayudar con eso. Si quieres preguntar otra cosa, aquí estoy.",
    "az": "Bu mövzuda kömək edə bilmirəm. Başqa bir şey soruşmaq istəsən, buradayam.",
}


async def generate_ai_response_stream(query: str, lang: str | None = None, region: str | None = None,
                                      with_sources: bool = False, explicit: bool = False,
                                      context_query: str | None = None):
    """Commandra summary, written only from the search results.

    with_sources=True: the first line is {"sources": [...]} (the results the
    summary was written from), then the text streams. If the results say
    nothing useful the model answers NO_ANSWER and nothing is sent at all.

    explicit=False is the automatic summary on the results page: not shown for
    queries a model classifies as unsafe (lib/safety.py). explicit=True is the
    user asking Commandra directly; it answers as it normally would.
    context_query: the search whose results to use, when it differs from the
    question (e.g. "... commandra" searched, "..." asked)."""
    q = (query or "").strip()
    if len(re.sub(r"\W", "", q)) < 3 or q.lower() in _NO_SUMMARY:
        return
    from lib import safety
    if await safety.classify(q) == "unsafe":
        if not explicit:
            return  # no automatic summary for unsafe queries
        # Asked directly: decline politely, in the user's language.
        if with_sources:
            yield json.dumps({"sources": []}) + "\n"
        yield _REFUSAL.get((lang or "en")[:2], _REFUSAL["en"])
        return
    ckey = f"{(lang or '')[:2]}|{query}"
    cached = await _get_cached_response(ckey)
    if cached:
        try:
            item = json.loads(cached)
            text, sources = item["text"], item.get("sources", [])
        except Exception:
            text, sources = cached, []
        if with_sources:
            yield json.dumps({"sources": sources}) + "\n"
        yield text
        return
    from lib import llm
    used_q, results = await _summary_context((context_query or "").strip() or q, region)
    if context_query:
        used_q = q  # the question; the results come from the search that was made
    picked = _relevant_results(used_q, results)
    if not picked:
        return
    pages = await _page_texts(picked)
    sources = [{"url": r.get("url"), "title": r.get("title", ""),
                "host": urllib.parse.urlparse(r.get("url") or "").netloc.removeprefix("www.")} for r in picked[:4]]
    full, head, started = "", "", False
    try:
        async for token in llm.stream(_commandra_messages(used_q, picked, lang, pages), temperature=0.3):
            full += token
            if not started:
                head += token
                if len(head.strip()) < 12 and "NO_ANSWER".startswith(head.strip()[:9] or "N"):
                    continue  # might be the refusal: hold until we know
                if head.strip().startswith("NO_ANSWER"):
                    return
                started = True
                if with_sources:
                    yield json.dumps({"sources": sources}) + "\n"
                yield head
                continue
            yield token
    except Exception as e:
        print(f"[Commandra] stream failed: {e}", flush=True)
    if not started and full.strip() and not full.strip().startswith("NO_ANSWER"):
        if with_sources:
            yield json.dumps({"sources": sources}) + "\n"
        yield full
        started = True
    if started and full.strip():
        await _save_cache(ckey, json.dumps({"text": full, "sources": sources}, ensure_ascii=False))


async def generate_rich_paa_answer_stream(question: str, lang: str | None = None, parent: str | None = None,
                                          region: str | None = None):
    """Expanded PAA answer: 3 supporting sources + a short AI answer (2-3 sentences).

    Sources come from the parent search's cached results (instant), ranked by
    how well they match the question; a free search for the question fills gaps.
    Never spends paid quota."""
    await _ensure_ai_table()
    cache_key = _paa_key(question, lang)
    async with get_db_connection() as conn:
        row = await conn.fetchrow("SELECT overview, sources FROM paa_rich_cache_v8 WHERE question = $1", cache_key)
    if row and (row["overview"] or "").strip() and json.loads(row["sources"] or "[]"):
        yield json.dumps({"type": "sources", "data": json.loads(row["sources"])}) + "\n"
        yield json.dumps({"type": "token", "data": row["overview"]}) + "\n"
        return

    pool: list = []
    if parent:
        web = await _web_entry(parent, region)
        if web and web.get("redirect"):
            web = await _web_entry(web["redirect"], region)
        pool += (web or {}).get("results", [])[:30]
        # The page this question was built from is always a good supporting source.
        try:
            async with get_db_connection() as conn:
                row = await conn.fetchrow("SELECT data FROM paa_questions_cache_v8 WHERE query = $1", _paa_key(parent, lang))
            for item in json.loads(row["data"]) if row else []:
                if item.get("question", "").strip().lower() == question.strip().lower() and item.get("url"):
                    pool.insert(0, {"url": item["url"], "title": item.get("title", ""), "snippet": item.get("answer", "")})
        except Exception:
            pass
    ranked = sorted(pool, key=lambda r: _overlap(question, f"{r.get('title')} {r.get('snippet')}"), reverse=True)
    picked, seen_urls = [], set()
    for r in ranked:
        if r.get("url") and r["url"] not in seen_urls and _overlap(question, f"{r.get('title')} {r.get('snippet')}") > 0.15:
            seen_urls.add(r["url"])
            picked.append(r)
        if len(picked) == 3:
            break
    if len(picked) < 3:
        try:
            from api.routers.web import fetch_external_results
            more = await asyncio.wait_for(fetch_external_results(question), 2.5)
        except Exception:
            more = []
        seen = {r.get("url") for r in picked}
        picked += [r for r in more if r.get("url") not in seen][: 3 - len(picked)]
    if len(picked) < 3:
        seen = {r.get("url") for r in picked}
        picked += [r for r in ranked if r.get("url") not in seen][: 3 - len(picked)]
    sources = [{"url": r["url"], "title": r.get("title", ""), "domain": urllib.parse.urlparse(r["url"]).netloc.lower(),
                "snippet": _normalize_snippet(r.get("snippet") or "", limit=300)} for r in picked if r.get("url")]
    yield json.dumps({"type": "sources", "data": sources}) + "\n"

    context = "\n".join(f"- {s['title']}: {s['snippet']}" for s in sources)
    language = _lang_name(lang) or "the language of the question"
    system = ("You answer 'People also ask' questions on a search results page. "
              f"Write in {language}. Answer in 2-3 sentences, 35 to 45 words in total. "
              "Lead with the direct answer. Use **bold** for at most two key terms. No headers, no lists, no intro.")
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": f"Question: {question}\n\nSources:\n{context}"}]
    from lib import llm
    full = ""
    async for token in llm.stream(messages, temperature=0.4):
        full += token
        yield json.dumps({"type": "token", "data": token}) + "\n"
    yield json.dumps({"type": "final_sources", "data": sources}) + "\n"
    if full.strip() and sources:
        async with get_db_connection() as conn:
            await conn.execute("""
                INSERT INTO paa_rich_cache_v8 (question, overview, sources, created_at)
                VALUES ($1, $2, $3, now())
                ON CONFLICT (question) DO UPDATE SET overview = EXCLUDED.overview, sources = EXCLUDED.sources,
                    created_at = EXCLUDED.created_at
            """, cache_key, full, json.dumps(sources))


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
        
        from lib import llm
        ans = (await llm.chat([{"role": "user", "content": prompt}], temperature=0.1, timeout=6) or "").strip()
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
    
    from lib import llm
    try:
        async for token in llm.stream([{"role": "user", "content": prompt}], temperature=0.1):
            yield json.dumps({"type": "token", "data": token}) + "\n"
    except Exception as e:
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"

_paa_building: set[str] = set()
_paa_tasks: dict[str, asyncio.Task] = {}

LANG_NAMES = {"tr": "Turkish", "en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
              "pt": "Portuguese", "ru": "Russian", "ar": "Arabic", "ja": "Japanese", "ko": "Korean", "zh": "Chinese",
              "nl": "Dutch", "az": "Azerbaijani", "id": "Indonesian", "hi": "Hindi"}


def _lang_name(lang: str | None) -> str | None:
    return LANG_NAMES.get((lang or "").lower()[:2])


def _paa_key(query: str, lang: str | None) -> str:
    q = query.strip().lower()
    return f"{lang.lower()[:2]}:{q}" if _lang_name(lang) else q


def _overlap(a: str, b: str) -> float:
    ta = {w for w in re.findall(r"\w+", (a or "").lower()) if len(w) > 2}
    tb = {w for w in re.findall(r"\w+", (b or "").lower()) if len(w) > 2}
    return len(ta & tb) / (len(ta) or 1)


async def _web_entry(query: str, region: str | None, fresh: bool = False):
    """The cached web search for this query (results + Google PAA when enriched)."""
    try:
        from lib import cache
        from api.routers.web import web_key
        for reg in dict.fromkeys([(region or "global").lower(), "global"]):
            entry = await cache.get("web", web_key(query, reg), fresh=fresh)
            if entry:
                return entry["data"]
    except Exception:
        pass
    return None


async def generate_related_questions_stream(query: str, region: str | None = None, lang: str | None = None):
    """
    People Also Ask, without ever making the user wait:
      1. Google's PAA from the cached search (SerpAPI enrichment) -> instant
      2. Rover's own generated PAA from an earlier search           -> instant
      3. Otherwise answer "pending" right away and build it in the
         background; it shows up on the next search for this query.
    """
    await _ensure_ai_table()
    cache_key = _paa_key(query, lang)
    try:
        web = await _web_entry(query, region)
        google_paa = [p for p in (web or {}).get("people_also_ask") or [] if p.get("question")]
        if google_paa:
            yield json.dumps({"type": "initial", "data": google_paa[:8]}) + "\n"
            return

        async with get_db_connection() as conn:
            row = await conn.fetchrow("SELECT data FROM paa_questions_cache_v8 WHERE query = $1", cache_key)
        if row:
            yield json.dumps({"type": "initial", "data": json.loads(row["data"])}) + "\n"
            return

        # First search for this query: the search results may still be landing
        # (this request runs in parallel with the search), so wait briefly.
        for _ in range(8):
            if web and web.get("results"):
                break
            await asyncio.sleep(0.2)
            web = await _web_entry(query, region)
        if web and web.get("results"):
            task = _paa_tasks.get(cache_key)
            if task is None and cache_key not in _paa_building:
                _paa_building.add(cache_key)
                task = asyncio.create_task(_build_paa(query, cache_key, web["results"], lang))
                _paa_tasks[cache_key] = task
                task.add_done_callback(lambda _t: _paa_tasks.pop(cache_key, None))
            if task is not None:
                # The box is already on screen as a skeleton: fill it now (~1-2 s)
                # instead of making the user search again. Slower builds finish in
                # the background and show next time.
                try:
                    await asyncio.wait_for(asyncio.shield(task), 4.0)
                except Exception:
                    pass
                async with get_db_connection() as conn:
                    row = await conn.fetchrow("SELECT data FROM paa_questions_cache_v8 WHERE query = $1", cache_key)
                if row:
                    yield json.dumps({"type": "initial", "data": json.loads(row["data"])}) + "\n"
                    return
        yield json.dumps({"type": "pending", "data": []}) + "\n"
    except Exception as e:
        print(f"[PAA] error: {e}")
        yield json.dumps({"type": "error", "message": str(e)}) + "\n"


async def cached_paa(query: str, lang: str | None = None) -> list:
    """Rover's own PAA from the database only (no model call), for the search response."""
    await _ensure_ai_table()
    async with get_db_connection() as conn:
        for key in dict.fromkeys([_paa_key(query, lang), query.strip().lower()]):
            row = await conn.fetchrow("SELECT data FROM paa_questions_cache_v8 WHERE query = $1", key)
            if row:
                return json.loads(row["data"])
    return []


async def schedule_paa(query: str, results: list, lang: str | None = None):
    """Called after a real (non-prefetch) search: build PAA once, in the background."""
    cache_key = _paa_key(query, lang)
    if cache_key in _paa_building or len(results) < 5:
        return
    try:
        await _ensure_ai_table()
        async with get_db_connection() as conn:
            if await conn.fetchval("SELECT 1 FROM paa_questions_cache_v8 WHERE query = $1", cache_key):
                return
    except Exception:
        return
    _paa_building.add(cache_key)
    task = asyncio.create_task(_build_paa(query, cache_key, results, lang))
    _paa_tasks[cache_key] = task  # a PAA request arriving now waits for this build
    task.add_done_callback(lambda _t: _paa_tasks.pop(cache_key, None))
    await task


async def _build_paa(query: str, cache_key: str, results: list, lang: str | None = None):
    """Ask the model for 8 questions grounded in the search results, answer each from the best-matching result."""
    try:
        hits = results[:12]
        contexts = "\n".join(f"Title: {r.get('title')}\nSnippet: {r.get('snippet')}" for r in hits)
        prompt = (
            f"Search query: {query}\n\nSearch results:\n{contexts}\n\n"
            "Write 6 questions people commonly ask about this query that these results answer. "
            f"Write them in {_lang_name(lang) or 'the language of the query'}. Return ONLY a JSON list of strings."
        )
        from lib import llm
        raw = await llm.chat([{"role": "user", "content": prompt}], temperature=0.3, timeout=25)
        if not raw:
            return
        parsed = llm.extract_json(raw)
        questions = list(parsed.values())[0] if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
        questions = [q for q in questions if isinstance(q, str) and 8 < len(q) < 160][:6]
        items, used = [], set()
        for q in questions:
            ranked = sorted(hits, key=lambda r: _overlap(q, f"{r.get('title')} {r.get('snippet')}"), reverse=True)
            best = next((r for r in ranked if r.get("url") not in used), ranked[0] if ranked else None)
            if not best:
                continue
            used.add(best.get("url"))
            items.append({"question": q, "answer": _normalize_snippet(best.get("snippet") or "", limit=280),
                          "url": best.get("url", ""), "title": best.get("title", "")})
        if items:
            async with get_db_connection() as conn:
                await conn.execute(
                    "INSERT INTO paa_questions_cache_v8 (query, data) VALUES ($1, $2) "
                    "ON CONFLICT (query) DO UPDATE SET data = EXCLUDED.data",
                    cache_key, json.dumps(items))
            print(f"[PAA] built {len(items)} for {query!r}", flush=True)
    except Exception as e:
        print(f"[PAA] build failed for {query!r}: {e}", flush=True)
    finally:
        _paa_building.discard(cache_key)


async def generate_related_searches_stream(query: str):
    """AI fallback for related searches (6 short terms)."""
    from lib import llm
    raw = await llm.chat([{"role": "user", "content":
                           f"Give 6 short related web searches for: {query}. Same language as the query. "
                           "Return ONLY a JSON list of strings."}], temperature=0.4, timeout=10)
    parsed = llm.extract_json(raw or "")
    terms = list(parsed.values())[0] if isinstance(parsed, dict) and parsed else parsed
    terms = [t for t in (terms or []) if isinstance(t, str)][:6]
    yield json.dumps({"type": "initial", "data": terms}) + "\n"


async def generate_recursive_questions(url: str, context: str, query: str):
    prompt = (
        f"Based on the following context from '{url}', generate 8 unique, high-quality, and curious questions that a user might ask next.\n"
        f"Search query: {query}\n"
        f"Context: {context[:2000]}\n"
        "For each question, provide a 1-sentence concise answer.\n"
        "Return ONLY a JSON list of objects: [{\"question\": \"...\", \"answer\": \"...\", \"url\": \"...\"}]"
    )
    
    from lib import llm
    try:
        raw = await llm.chat([{"role": "user", "content": prompt}], temperature=0.7, timeout=15)
        parsed = llm.extract_json(raw or "")
        items = list(parsed.values())[0] if isinstance(parsed, dict) and parsed else parsed
        items = [i for i in (items or []) if isinstance(i, dict) and i.get("question")]
        for item in items:
            item.setdefault("url", url)
            if not item.get("url"):
                item["url"] = url
        return items
    except: pass
    return []
