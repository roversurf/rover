import re
import aiohttp
import asyncio
import time
from datetime import datetime
from lib.db import get_db_connection

# ─── In-flight task registry (key → asyncio.Task) ────────────────────────────
_in_flight: dict[str, asyncio.Task] = {}

# ─── Global aiohttp session (reuse TCP connections) ──────────────────────────
_wiki_session: aiohttp.ClientSession | None = None
_WIKI_UA = {"User-Agent": "RovericEngine/1.0 (contact@rover.com)"}
_WIKI_TIMEOUT = aiohttp.ClientTimeout(total=4.0)

async def _get_wiki_session() -> aiohttp.ClientSession:
    global _wiki_session
    if _wiki_session is None or _wiki_session.closed:
        connector = aiohttp.TCPConnector(
            limit=20,
            ttl_dns_cache=300,
            enable_cleanup_closed=True,
        )
        _wiki_session = aiohttp.ClientSession(
            headers=_WIKI_UA,
            timeout=_WIKI_TIMEOUT,
            connector=connector,
        )
    return _wiki_session

async def close_wiki_session():
    global _wiki_session
    if _wiki_session and not _wiki_session.closed:
        await _wiki_session.close()
        _wiki_session = None

# Ensure the DB table exists once
_db_initialized = False
async def _init_db_once():
    global _db_initialized
    if _db_initialized:
        return
    async with get_db_connection() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_graph (
                query text PRIMARY KEY,
                data jsonb NOT NULL,
                updated_at timestamp DEFAULT now()
            )
        """)
    _db_initialized = True

# ─── Wikidata property IDs → English display labels ───────────────────────────
WIKIDATA_PROPS = {
    "P569": "Born",
    "P570": "Died",
    "P19":  "Birthplace",
    "P20":  "Place of Death",
    "P800": "Notable Works",
    "P106": "Occupation",
    "P69":  "Education",
    "P102": "Political Party",
    "P54":  "Grandchildren",
    "P26":  "Spouse",
    "P40":  "Children",
    "P3373": "Siblings"
}

_MONTHS = {
    "tr": ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
           "November", "Dezember"],
}


def _format_date(raw: str, lang: str = "en") -> str:
    """Wikidata time ('+1881-05-19T00:00:00Z', month/day may be 00) in the article's language."""
    m = re.match(r"^[+-]?(\d{1,4})-(\d{2})-(\d{2})", raw or "")
    if not m:
        return (raw or "").lstrip("+").split("T")[0]
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    months = _MONTHS.get(lang, _MONTHS["en"])
    if not mo:
        return str(y)
    if not d:
        return f"{months[mo - 1]} {y}"
    return f"{d} {months[mo - 1]} {y}" if lang != "en" else f"{months[mo - 1]} {d}, {y}"


def _parse_entity_facts(entity: dict, all_entities: dict, lang: str = "en") -> dict:
    claims = entity.get("claims", {})
    # First, collect all raw property values
    raw_facts: dict[str, list[str]] = {}
    for pid in WIKIDATA_PROPS:
        if pid not in claims:
            continue
        values = []
        for claim in claims[pid][:10]:
            snak = claim.get("mainsnak", {})
            dv = snak.get("datavalue", {})
            dtype = dv.get("type")
            val = dv.get("value")
            if val is None: continue

            if dtype == "time":
                formatted = _format_date(val.get("time", ""), lang)
                if formatted: values.append(formatted)
            elif dtype == "wikibase-entityid":
                qid = val.get("id", "")
                ref_entity = all_entities.get(qid, {})
                labels = ref_entity.get("labels", {})
                lbl = (labels.get(lang) or labels.get("en") or {}).get("value") or qid
                if lbl and lbl != qid: values.append(lbl)
            elif dtype == "string":
                values.append(str(val))
            elif dtype == "monolingualtext":
                values.append(val.get("text", ""))
        
        if values:
            raw_facts[pid] = values

    # Now build the final facts in the exact requested order
    final_facts: dict[str, list[str]] = {}

    # 1. Born (P569) + Birthplace (P19)
    born_dates = raw_facts.get("P569", [])
    born_places = raw_facts.get("P19", [])
    if born_dates:
        d = born_dates[0]
        p = born_places[0] if born_places else ""
        final_facts["Born"] = [f"{d} ({p})"] if p else [d]
    elif born_places:
        final_facts["Born"] = [born_places[0]]

    # 2. Died (P570) + Place of Death (P20)
    died_dates = raw_facts.get("P570", [])
    died_places = raw_facts.get("P20", [])
    if died_dates:
        d = died_dates[0]
        p = died_places[0] if died_places else ""
        final_facts["Died"] = [f"{d} ({p})"] if p else [d]
    elif died_places:
        final_facts["Died"] = [died_places[0]]

    # Map the remaining specific fields in the exact order
    exact_order = [
        ("P800", "Notable Works"),
        ("P106", "Occupation"),
        ("P69",  "Education"),
        ("P102", "Political Party"),
        ("P54",  "Grandchildren"),
        ("P26",  "Spouse"),
        ("P40",  "Children"),
        ("P3373","Siblings")
    ]

    for pid, label in exact_order:
        if pid in raw_facts:
            final_facts[label] = raw_facts[pid][:10]

    return final_facts

async def _fetch_wikidata_facts(qid: str, session: aiohttp.ClientSession, lang: str = "en") -> dict:
    """{"facts": {...}, "subtitle": "short description"} with labels in `lang` (English fallback)."""
    base = "https://www.wikidata.org/w/api.php"
    langs = f"{lang}|en" if lang != "en" else "en"

    params1 = {"action": "wbgetentities", "ids": qid, "props": "claims|labels|descriptions",
               "languages": langs, "format": "json"}
    try:
        async with session.get(base, params=params1) as r:
            if r.status != 200:
                return {}
            data1 = await r.json(content_type=None)

        entity = data1.get("entities", {}).get(qid, {})
        claims = entity.get("claims", {})

        ref_qids: set[str] = set()
        for pid in WIKIDATA_PROPS:
            for claim in claims.get(pid, [])[:10]:
                dv = claim.get("mainsnak", {}).get("datavalue", {})
                if dv.get("type") == "wikibase-entityid":
                    ref_qids.add(dv["value"]["id"])

        all_entities: dict = {qid: entity}
        if ref_qids:
            params2 = {"action": "wbgetentities", "ids": "|".join(list(ref_qids)[:50]),
                       "props": "labels", "languages": langs, "format": "json"}
            async with session.get(base, params=params2) as r2:
                if r2.status == 200:
                    resp_json = await r2.json(content_type=None)
                    all_entities.update(resp_json.get("entities", {}))

        desc = entity.get("descriptions", {})
        subtitle = (desc.get(lang) or desc.get("en") or {}).get("value")
        # Official website (P856): lets "hacker news" put news.ycombinator.com first.
        website = None
        for claim in claims.get("P856", [])[:3]:
            val = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
            if isinstance(val, str) and val.startswith("http"):
                website = val
                break
        return {"facts": _parse_entity_facts(entity, all_entities, lang), "subtitle": subtitle, "website": website}

    except Exception as e:
        print(f"Wikidata error: {e}")
        return {"facts": {}, "subtitle": None}

# Queries that ask to *do* something (watch, download, buy, log in, an episode...)
# are not looking for an encyclopedia entry: no knowledge panel for them.
_ACTION = re.compile(
    r"\b(izle|seyret|indir|download|watch|stream|online|bölüm|bolum|sezon|episode|season|ep\s?\d+|s\d+e\d+|"
    r"fiyat|fiyatı|price|satın|buy|kampanya|indirim|giriş|giris|login|sign in|nasıl|nasil|how to|tarifi|"
    r"yakınımda|near me|apk|crack|torrent|full hd|1080p|720p|altyazılı|türkçe dublaj|lyrics|şarkı sözleri)\b",
    re.I)
_STOP = {"the", "a", "an", "of", "and", "ve", "ile", "bir", "de", "da", "in", "on", "for", "to", "is"}


def _tokens(text: str) -> list[str]:
    import unicodedata
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ı", "i")
    return [w for w in re.findall(r"[a-z0-9]+", t) if w not in _STOP]


_GREETING = {"sa", "as", "selam", "merhaba", "slm", "mrb", "hi", "hello", "hey", "naber", "nbr", "test", "deneme"}


def is_entity_query(q: str) -> bool:
    """Short, noun-like queries (a person, place, thing) get a panel; tasks,
    greetings and 1-2 letter queries don't."""
    q = (q or "").strip()
    if not q or _ACTION.search(q) or q.lower() in _GREETING:
        return False
    if len(re.sub(r"\W", "", q)) < 3:
        return False
    toks = _tokens(q)
    return 0 < len(toks) <= 5 and not re.search(r"\d+\s*\.\s*(sezon|bölüm|season|episode)", q, re.I)


def title_matches(query: str, title: str) -> bool:
    """The article must be *about* the query: most title words appear in the query,
    or every query word appears in the title (Atatürk -> Mustafa Kemal Atatürk)."""
    # Every word of the query must be in the title: "qwant junior" is not "Qwant",
    # "attack on titan 2. sezon" is not a season page of another show.
    qt, tt = set(_tokens(query)), set(_tokens(re.sub(r"\(.*?\)", "", title or "")))
    if not qt or not tt:
        return False
    return qt <= tt


def _clean_query(q: str) -> str:
    q_lower = q.lower().strip()
    prefixes = ["who is ", "what is ", "where is ", "who was ", "what was ", "quien es ", "que es ", "kimdir ", "nedir ", "nerededir "]
    for p in prefixes:
        if q_lower.startswith(p):
            q_lower = q_lower[len(p):].strip()
            
    suffixes = [" kimdir", " nedir", " kim", " neresi", " nerede"]
    for s in suffixes:
        if q_lower.endswith(s):
            q_lower = q_lower[:-len(s)].strip()
            
    if q_lower.endswith("?"):
        q_lower = q_lower[:-1].strip()
        
    return q_lower or q.strip()

async def _do_fetch(query: str, force_network: bool = False) -> dict | None:
    query = _clean_query(query)
    cache_key = query.lower().strip()
    await _init_db_once()

    if not force_network:
        # 1st layer: Check persistent PostgreSQL cache! 
        import json
        async with get_db_connection() as conn:
            row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1", cache_key)
            if row:
                if isinstance(row, str):
                    return json.loads(row)
                return row

    # Detect query language to pick the best Wikipedia
    def _detect_wiki_lang(q: str) -> list[str]:
        """Return list of Wikipedia language codes to try, best first."""
        import unicodedata
        langs = []
        # Check for Turkish characters
        if any(c in q.lower() for c in 'çğıöşü'):
            langs.append("tr")
        # Check for non-Latin scripts
        for char in q:
            if char.isalpha():
                try:
                    name = unicodedata.name(char, '').lower()
                    if 'cjk' in name or 'chinese' in name:
                        langs.append("zh")
                        break
                    elif 'hangul' in name or 'korean' in name:
                        langs.append("ko")
                        break
                    elif 'hiragana' in name or 'katakana' in name:
                        langs.append("ja")
                        break
                    elif 'cyrillic' in name:
                        langs.append("ru")
                        break
                    elif 'arabic' in name:
                        langs.append("ar")
                        break
                    elif 'devanagari' in name:
                        langs.append("hi")
                        break
                except ValueError:
                    pass
        # Always try English as fallback
        if "en" not in langs:
            langs.append("en")
        return langs

    wiki_langs = _detect_wiki_lang(query)

    try:
        session = await _get_wiki_session()
        result = None
        
        # Try languages in PARALLEL for maximum speed
        async def _try_lang(lang: str):
            wiki_url = f"https://{lang}.wikipedia.org/w/api.php"
            wiki_params = {
                "action": "query",
                "generator": "search",
                "gsrsearch": query,
                "gsrlimit": "5",
                "prop": "extracts|pageprops|pageimages",
                "exsentences": "5",
                "exintro": "1",
                "explaintext": "1",
                "pithumbsize": "600",
                "format": "json"
            }
            try:
                async with session.get(wiki_url, params=wiki_params) as response:
                    if response.status != 200:
                        return None
                    data = await response.json()
                
                pages = data.get("query", {}).get("pages", {})
                if not pages:
                    return None
                
                pages_list = sorted(pages.values(), key=lambda x: x.get("index", 999))
                
                valid_page = None
                for page in pages_list:
                    if "missing" in page:
                        continue
                    if not title_matches(query, page.get("title", "")):
                        continue
                    extract = page.get("extract", "")
                    if not extract or len(extract) < 40:
                        continue
                    ext_lower = extract.lower()[:150]
                    if "disambiguation" in ext_lower or "anlam ayrımı" in ext_lower or "refer to:" in ext_lower or "adlı kişiler" in ext_lower:
                        continue
                    valid_page = page
                    break
                
                if not valid_page:
                    return None

                title = valid_page.get("title")
                extract = valid_page.get("extract")
                thumbnail = valid_page.get("thumbnail", {}).get("source")
                qid = valid_page.get("pageprops", {}).get("wikibase_item")
                page_url = f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}"

                facts, subtitle, website = {}, None, None
                if qid:
                    wd = await _fetch_wikidata_facts(qid, session, lang)
                    facts, subtitle, website = wd.get("facts") or {}, wd.get("subtitle"), wd.get("website")

                return {
                    "title": title,
                    "extract": extract,
                    "thumbnail": thumbnail,
                    "url": page_url,
                    "facts": facts,
                    "subtitle": subtitle,
                    "website": website,
                    "lang": lang,
                    "_lang": lang,
                }
            except Exception:
                return None

        # Fire all language lookups in parallel
        results = await asyncio.gather(*[_try_lang(lang) for lang in wiki_langs])
        
        # Pick the first successful result (priority order preserved)
        for r in results:
            if r is not None:
                result = r
                break
        
        if result:
            result.pop("_lang", None)
            import json
            async with get_db_connection() as conn:
                await conn.execute("""
                    INSERT INTO knowledge_graph (query, data, updated_at) 
                    VALUES ($1, $2, now()) 
                    ON CONFLICT (query) DO UPDATE SET data = EXCLUDED.data, updated_at = now()
                """, cache_key, json.dumps(result))
            return result
        
        return None

    except asyncio.TimeoutError:
        return None
    except Exception as e:
        print(f"Wiki fetch error: {e}")
        return None
    finally:
        _in_flight.pop(cache_key, None)

async def _trigger_background_update_if_needed(query: str):
    query = _clean_query(query)
    cache_key = query.lower().strip()
    if cache_key in _in_flight:
        return
    await _init_db_once()
    async with get_db_connection() as conn:
        row = await conn.fetchrow("SELECT updated_at FROM knowledge_graph WHERE query = $1", cache_key)
        
        # If no row, or older than 3 days (3-4 days update logic), force a background fetch!
        if not row or (datetime.now() - row['updated_at']).days >= 3:
            _in_flight[cache_key] = asyncio.create_task(_do_fetch(query, force_network=True))

def prewarm(query: str) -> None:
    # Fire and forget the update check instantly
    if is_entity_query(query):
        asyncio.create_task(_trigger_background_update_if_needed(query))

async def cached_summary(query: str) -> dict | None:
    """Knowledge panel from the database only (no network). Used inside the search response."""
    if not is_entity_query(query):
        return None
    key = _clean_query(query).lower().strip()
    try:
        await _init_db_once()
        async with get_db_connection() as conn:
            row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1", key)
    except Exception:
        return None
    if not row:
        return None
    import json
    data = json.loads(row) if isinstance(row, str) else row
    if data and ("lang" not in data or "website" not in data) and key not in _in_flight:
        # Stored before facts were localised: refetch once in the background.
        _in_flight[key] = asyncio.create_task(_do_fetch(query, force_network=True))
    return data if data and title_matches(query, data.get("title", "")) else None


async def fetch_wikipedia_summary(query: str) -> dict | None:
    if not is_entity_query(query):
        return None
    query = _clean_query(query)
    key = query.lower().strip()
    
    # 1. DB Quick Check: ALWAYS return instantly if we have ANY data (even if 4 days old).
    # The background prewarm logic is already currently redownloading it for next time!
    await _init_db_once()
    async with get_db_connection() as conn:
        row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1", key)
        if row:
            import json
            data = json.loads(row) if isinstance(row, str) else row
            # Older entries were matched loosely; drop the ones about something else.
            if data and title_matches(query, data.get("title", "")):
                return data
            return None

    # 2. Wait for in-flight task ONLY if we have absolutely nothing in DB
    task = _in_flight.get(key)
    if task is not None:
        return await task

    # 3. Last fallback (should rarely hit)
    return await _do_fetch(query, force_network=True)

