import re
import urllib.parse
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
    "P3373": "Siblings",
    # Video games, films, books, albums (Google shows these for games)
    "P178": "Developer",
    "P179": "Series",
    "P287": "Designer",
    "P123": "Publisher",
    "P577": "Release date",
    "P136": "Genres",
    "P400": "Platforms",
}

# Social profiles on Wikidata -> profile links under the panel.
PROFILE_PROPS = {
    "P2003": ("Instagram", "https://www.instagram.com/{}"),
    "P2002": ("X", "https://x.com/{}"),
    "P2397": ("YouTube", "https://www.youtube.com/channel/{}"),
    "P2013": ("Facebook", "https://www.facebook.com/{}"),
    "P7085": ("TikTok", "https://www.tiktok.com/@{}"),
    "P6634": ("LinkedIn", "https://www.linkedin.com/in/{}"),
    "P2037": ("GitHub", "https://github.com/{}"),
    "P1651": ("YouTube", "https://www.youtube.com/watch?v={}"),
}
# Music platforms on Wikidata -> "Listen" buttons (their presence also marks a musician).
LISTEN_PROPS = {
    "P2397": [("YouTube", "https://www.youtube.com/channel/{}"), ("YouTube Music", "https://music.youtube.com/channel/{}")],
    "P1902": [("Spotify", "https://open.spotify.com/artist/{}")],
    "P2850": [("Apple Music", "https://music.apple.com/artist/{}")],
    "P2722": [("Deezer", "https://www.deezer.com/artist/{}")],
    "P3040": [("SoundCloud", "https://soundcloud.com/{}")],
}
MUSIC_IDS = ("P1902", "P2850", "P2722", "P3040")
# Pages that are not one entity: disambiguation, family name, given name, list.
NOT_AN_ENTITY = {"Q4167410", "Q101352", "Q202444", "Q13406463", "Q4167836", "Q12308941", "Q11879590", "Q3409032"}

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
        ("P178", "Developer"),
        ("P179", "Series"),
        ("P287", "Designer"),
        ("P123", "Publisher"),
        ("P577", "Release date"),
        ("P136", "Genres"),
        ("P400", "Platforms"),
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
            vals = raw_facts[pid][:10]
            if pid == "P577":
                vals = vals[:1]  # one release date per platform/region otherwise: the first is the original
            final_facts[label] = list(dict.fromkeys(vals))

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
        def ids(pid):
            return [c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id")
                    for c in claims.get(pid, []) if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), dict)]

        def strings(pid):
            return [c.get("mainsnak", {}).get("datavalue", {}).get("value") for c in claims.get(pid, [])
                    if isinstance(c.get("mainsnak", {}).get("datavalue", {}).get("value"), str)]

        profiles, seen_names = [], set()
        for pid, (name, tmpl) in PROFILE_PROPS.items():
            for v in strings(pid)[:1]:
                if name not in seen_names:
                    seen_names.add(name)
                    profiles.append({"name": name, "url": tmpl.format(v)})
        if website:
            profiles.append({"name": "Web", "url": website})
        listen = [{"name": n, "url": tmpl.format(v)} for pid, pairs in LISTEN_PROPS.items()
                  for v in strings(pid)[:1] for n, tmpl in pairs]
        labels = entity.get("labels", {})
        name = (labels.get(lang) or labels.get("en") or {}).get("value")
        return {"facts": _parse_entity_facts(entity, all_entities, lang), "subtitle": subtitle, "website": website,
                "occupations": [o for o in ids("P106") if o][:6],
                "music": any(strings(pid) for pid in MUSIC_IDS), "listen": listen if any(strings(pid) for pid in MUSIC_IDS) else [],
                "name": name,
                "types": [t for t in ids("P31") if t], "human": "Q5" in ids("P31"),
                "series": (ids("P179") or [None])[0], "commons": (strings("P373") or [None])[0],
                "profiles": profiles}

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


def _key(q: str) -> str:
    """Cache key: "İlber" and "ilber" are the same query."""
    import unicodedata
    return unicodedata.normalize("NFC", _clean_query(q).lower()).replace("\u0307", "").strip()


def _clean_query(q: str) -> str:
    q_lower = q.lower().replace("\u0307", "").strip()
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

async def _do_fetch(query: str, force_network: bool = False, prefer_lang: str | None = None,
                    exact: tuple[str, str] | None = None, store_key: str | None = None,
                    alt: list[dict] | None = None) -> dict | None:
    cache_key = store_key or _key(query)
    query = _clean_query(query)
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
    if exact:
        wiki_langs = [exact[0]]  # the article the search results point to
    elif prefer_lang and prefer_lang[:2].isalpha():
        wiki_langs = list(dict.fromkeys([prefer_lang[:2].lower(), *wiki_langs]))

    try:
        session = await _get_wiki_session()
        result = None
        
        # Try languages in PARALLEL for maximum speed
        async def _try_lang(lang: str):
            wiki_url = f"https://{lang}.wikipedia.org/w/api.php"
            target = {"titles": exact[1], "redirects": "1"} if exact else {
                "generator": "search", "gsrsearch": query, "gsrlimit": "5"}
            wiki_params = {
                "action": "query",
                **target,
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
                
                # First page that is one entity: not a disambiguation page (Wikipedia's own
                # flag) and not a family name / given name / list (Wikidata "instance of").
                valid_page, wd, others = None, {}, []
                for page in pages_list:
                    if "missing" in page or "disambiguation" in (page.get("pageprops") or {}):
                        continue
                    if not exact and not title_matches(query, page.get("title", "")):
                        continue
                    extract = page.get("extract", "")
                    if not extract or len(extract) < 40:
                        continue
                    qid = (page.get("pageprops") or {}).get("wikibase_item")
                    if valid_page is not None:
                        others.append({"title": page.get("title"), "qid": qid, "lang": lang})
                        continue
                    wd = await _fetch_wikidata_facts(qid, session, lang) if qid else {}
                    if set(wd.get("types") or []) & NOT_AN_ENTITY:
                        continue
                    valid_page = page

                if not valid_page:
                    return None

                title = valid_page.get("title")
                extract = valid_page.get("extract")
                thumbnail = valid_page.get("thumbnail", {}).get("source")
                qid = valid_page.get("pageprops", {}).get("wikibase_item")
                page_url = f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}"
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
                    "qid": qid,
                    "types": wd.get("types") or [],
                    "human": bool(wd.get("human")),
                    "profiles": wd.get("profiles") or [],
                    "music": bool(wd.get("music")),
                    "occupations": wd.get("occupations") or [],
                    "listen": wd.get("listen") or [],
                    "name": wd.get("name") or title,
                    "_series": wd.get("series"),
                    "_others": others[:4],
                    "_commons": wd.get("commons"),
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
            series, commons = result.pop("_series", None), result.pop("_commons", None)
            others = (result.pop("_others", None) or []) + [a for a in alt or [] if a.get("title") != result["title"]]
            await _store(cache_key, result)
            # The panel is usable now; the extras (Commons photos, related pages,
            # books) follow a second or two later in the same row.
            asyncio.create_task(_add_extras(cache_key, dict(result), series, commons, others))
            return result
        
        return None

    except asyncio.TimeoutError:
        return None
    except Exception as e:
        print(f"Wiki fetch error: {e}")
        return None
    finally:
        _in_flight.pop(cache_key, None)

async def _store(cache_key: str, data: dict):
    import json
    async with get_db_connection() as conn:
        await conn.execute("""
            INSERT INTO knowledge_graph (query, data, updated_at)
            VALUES ($1, $2, now())
            ON CONFLICT (query) DO UPDATE SET data = EXCLUDED.data, updated_at = now()
        """, cache_key, json.dumps(data))


async def _json(session: aiohttp.ClientSession, url: str, params: dict, timeout: float = 6.0):
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
            return await r.json(content_type=None) if r.status == 200 else None
    except Exception:
        return None


async def _commons_photos(session, category: str | None) -> list[str]:
    """Photos of the entity from its Wikimedia Commons category (real photos of the person/place)."""
    if not category:
        return []
    data = await _json(session, "https://commons.wikimedia.org/w/api.php", {
        "action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{category}", "gcmtype": "file",
        "gcmlimit": "20", "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": "500", "format": "json"})
    out = []
    for page in ((data or {}).get("query") or {}).get("pages", {}).values():
        info = (page.get("imageinfo") or [{}])[0]
        w, h = info.get("width") or 0, info.get("height") or 0
        if info.get("mime") in ("image/jpeg", "image/png") and w >= 300 and h and 0.5 <= w / h <= 2.2 and info.get("thumburl"):
            out.append(info["thumburl"])
    return out[:8]


async def _page_thumbs(session, lang: str, titles: list[str]) -> dict:
    """Article title -> thumbnail (non-free covers included, like Wikipedia shows them)."""
    if not titles:
        return {}
    data = await _json(session, f"https://{lang}.wikipedia.org/w/api.php", {
        "action": "query", "titles": "|".join(titles[:20]), "prop": "pageimages", "piprop": "thumbnail",
        "pithumbsize": "240", "pilicense": "any", "format": "json", "redirects": "1"})
    return {p.get("title"): (p.get("thumbnail") or {}).get("source")
            for p in ((data or {}).get("query") or {}).get("pages", {}).values() if p.get("thumbnail")}


async def _series_items(session, lang: str, series: str, self_qid: str | None) -> list[dict]:
    """Other works in the same series (other games of the series), oldest first."""
    sparql = f"""
      SELECT ?item ?itemLabel (MIN(?d) AS ?date) (SAMPLE(?a) AS ?article) WHERE {{
        ?item wdt:P179 wd:{series} .
        OPTIONAL {{ ?item wdt:P577 ?d }}
        OPTIONAL {{ ?a schema:about ?item ; schema:isPartOf <https://{lang}.wikipedia.org/> }}
        SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{lang},en". }}
      }} GROUP BY ?item ?itemLabel LIMIT 25"""
    data = await _json(session, "https://query.wikidata.org/sparql", {"query": sparql, "format": "json"}, 8)
    rows = []
    for b in ((data or {}).get("results") or {}).get("bindings", []):
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        if qid == self_qid:
            continue
        art = (b.get("article") or {}).get("value")
        title = urllib.parse.unquote(art.rsplit("/", 1)[-1]).replace("_", " ") if art else None
        rows.append({"title": b.get("itemLabel", {}).get("value", ""), "article": title,
                     "year": (b.get("date") or {}).get("value", "")[:4] or None})
    thumbs = await _page_thumbs(session, lang, [r["article"] for r in rows if r["article"]])
    out = [{"title": r["title"], "year": r["year"], "image": thumbs.get(r["article"])} for r in rows
           if r["title"] and not re.match(r"^Q\d+$", r["title"])]
    out = [r for r in out if r["image"]] or out
    return sorted(out, key=lambda r: r["year"] or "9999")[:10]


async def _same_kind(session, qids: list[str], types: list[str]) -> set[str]:
    """Which of `qids` are instances of one of `types` (video game, film, ...)."""
    if not qids or not types:
        return set()
    sparql = "SELECT DISTINCT ?item WHERE { VALUES ?item { %s } VALUES ?t { %s } ?item wdt:P31 ?t }" % (
        " ".join(f"wd:{q}" for q in qids), " ".join(f"wd:{t}" for t in types[:5]))
    data = await _json(session, "https://query.wikidata.org/sparql", {"query": sparql, "format": "json"}, 8)
    return {b["item"]["value"].rsplit("/", 1)[-1] for b in ((data or {}).get("results") or {}).get("bindings", [])}


async def _humans(session, qids: list[str]) -> set[str]:
    if not qids:
        return set()
    sparql = "SELECT ?item WHERE { VALUES ?item { %s } ?item wdt:P31 wd:Q5 }" % " ".join(f"wd:{q}" for q in qids)
    data = await _json(session, "https://query.wikidata.org/sparql", {"query": sparql, "format": "json"}, 8)
    return {b["item"]["value"].rsplit("/", 1)[-1] for b in ((data or {}).get("results") or {}).get("bindings", [])}


async def _with_values(session, qids: list[str], prop: str, values: list[str]) -> set[str]:
    """Which of `qids` have one of `values` for `prop` (e.g. occupation = rapper)."""
    if not qids or not values:
        return set()
    sparql = "SELECT DISTINCT ?item WHERE { VALUES ?item { %s } VALUES ?v { %s } ?item wdt:%s ?v }" % (
        " ".join(f"wd:{q}" for q in qids), " ".join(f"wd:{v}" for v in values[:6]), prop)
    data = await _json(session, "https://query.wikidata.org/sparql", {"query": sparql, "format": "json"}, 8)
    return {b["item"]["value"].rsplit("/", 1)[-1] for b in ((data or {}).get("results") or {}).get("bindings", [])}


async def _similar_pages(session, lang: str, title: str, people: bool = False, types: list[str] | None = None,
                         occupations: list[str] | None = None) -> list[dict]:
    """Wikipedia's "more like this" for the article. For a person: people of the same
    occupation (a rapper -> rappers, not every Turkish public figure)."""
    data = await _json(session, f"https://{lang}.wikipedia.org/w/api.php", {
        "action": "query", "generator": "search", "gsrsearch": f"morelike:{title}", "gsrlimit": "40",
        "prop": "pageimages|description|pageprops", "ppprop": "wikibase_item", "piprop": "thumbnail",
        "pithumbsize": "240", "pilicense": "any", "format": "json"})
    pages = sorted(((data or {}).get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    pages = [p for p in pages if p.get("thumbnail") and p.get("title") != title]
    qids = [(p.get("pageprops") or {}).get("wikibase_item") for p in pages if (p.get("pageprops") or {}).get("wikibase_item")]
    if people:
        keep = await _with_values(session, qids, "P106", occupations or []) if occupations else set()
        if len(keep) < 4:
            keep |= await _humans(session, qids) if not occupations else set()
        pages = [p for p in pages if (p.get("pageprops") or {}).get("wikibase_item") in keep]
    elif types:
        keep = await _same_kind(session, qids, types)  # similar games for a game, films for a film
        pages = [p for p in pages if (p.get("pageprops") or {}).get("wikibase_item") in keep]
    return [{"title": p["title"], "image": p["thumbnail"]["source"], "year": None, "description": p.get("description")}
            for p in pages][:16]


async def _books(session, author: str) -> list[dict]:
    """The author's books with covers (Open Library), most-published first."""
    data = await _json(session, "https://openlibrary.org/search.json", {
        "author": author, "limit": "30", "sort": "editions",
        "fields": "key,title,first_publish_year,cover_i,author_name"}, 8)
    want = re.findall(r"\w+", _key(author))
    surname = want[-1] if want else ""

    def same_person(name: str) -> bool:
        toks = re.findall(r"\w+", _key(name))
        # "Kemal Atatürk" / "Atatürk, Kemal" for "Mustafa Kemal Atatürk": surname + most of the name
        return surname in toks and sum(t in toks for t in want) >= max(1, len(want) // 2)

    out, seen = [], set()
    for d in (data or {}).get("docs", []):
        if not d.get("cover_i") or not any(same_person(n) for n in d.get("author_name") or []):
            continue
        t = (d.get("title") or "").strip()
        import unicodedata
        k = "".join(c for c in unicodedata.normalize("NFKD", _key(t)) if c.isalnum())
        if not t or k in seen:
            continue
        seen.add(k)
        out.append({"title": t, "year": d.get("first_publish_year"),
                    "cover": f"https://covers.openlibrary.org/b/id/{d['cover_i']}-M.jpg"})
    return out[:12] if len(out) >= 3 else []


def _plain_name(name: str) -> str:
    return re.sub(r"\s*\(.*?\)\s*", " ", name or "").strip()  # "Uzi (rapçi)" -> "Uzi"


async def _songs(session, name: str) -> list[dict]:
    """The artist's songs from Apple's free iTunes catalogue: title, album, year, cover."""
    artist = _plain_name(name)
    data = await _json(session, "https://itunes.apple.com/search", {
        "term": artist, "entity": "song", "attribute": "artistTerm", "country": "tr", "limit": "50"}, 8)
    want = _key(artist)
    out, seen = [], set()
    for t in (data or {}).get("results", []):
        if _key(t.get("artistName") or "").split(",")[0].split(" & ")[0].strip() != want:
            continue  # only the artist's own songs (not same-name artists, not features of others)
        k = _key(t.get("trackName") or "")
        if not k or k in seen:
            continue
        seen.add(k)
        out.append({"title": t.get("trackName"), "album": t.get("collectionName"),
                    "year": (t.get("releaseDate") or "")[:4] or None,
                    "cover": (t.get("artworkUrl100") or "").replace("100x100bb", "200x200bb") or None,
                    "url": t.get("trackViewUrl")})
    return out[:24]


async def _events(name: str) -> list[dict] | None:
    """Upcoming concerts (Google Events through SerpAPI: Bubilet, Biletix, Bandsintown ...).
    Asked once per musician when the panel is (re)built, i.e. every few days, never per search."""
    try:
        from metasearch.engines import serpapi
        return await serpapi.artist_events(_plain_name(name))
    except Exception as e:
        print(f"[WIKI] events error: {e}", flush=True)
        return None


async def _candidates(session, others: list[dict]) -> list[dict]:
    """Other entities with the same name and the links that identify them (official site,
    Spotify, YouTube, Instagram ...): the search response picks the one the results are about."""
    async def one(o):
        if not o.get("qid"):
            return None
        wd = await _fetch_wikidata_facts(o["qid"], session, o["lang"])
        if set(wd.get("types") or []) & NOT_AN_ENTITY:
            return None
        urls = [u for u in [wd.get("website"), *[p["url"] for p in wd.get("profiles") or []],
                            *[p["url"] for p in wd.get("listen") or []]] if u]
        return {"title": o["title"], "lang": o["lang"], "qid": o["qid"], "urls": urls}
    got = await asyncio.gather(*[one(o) for o in others[:4]], return_exceptions=True)
    return [c for c in got if isinstance(c, dict)]


async def _sections(session, lang: str, title: str) -> list[dict]:
    """The article's first top-level sections (shown as pills under its result)."""
    data = await _json(session, f"https://{lang}.wikipedia.org/w/api.php", {
        "action": "parse", "page": title, "prop": "sections", "format": "json", "redirects": "1"})
    secs = ((data or {}).get("parse") or {}).get("sections") or []
    top = [{"title": re.sub(r"<[^>]+>", "", x.get("line", "")), "anchor": x.get("anchor")}
           for x in secs if str(x.get("toclevel")) == "1" and x.get("anchor")]
    # The last top-level sections of an article are its references / links / see-also:
    # leave them out, and short articles (under 4 sections) get no pills, like Google.
    return top[:-2][:4] if len(top) >= 4 else []


async def _add_extras(cache_key: str, result: dict, series: str | None, commons: str | None,
                      others: list[dict] | None = None):
    try:
        session = await _get_wiki_session()
        result["candidates"] = await _candidates(session, others or [])
        lang = result.get("lang") or "en"
        kinds = [t for t in result.get("types") or [] if t not in NOT_AN_ENTITY]
        related_task = (_series_items(session, lang, series, result.get("qid")) if series
                        else _similar_pages(session, lang, result["title"], people=bool(result.get("human")), types=kinds,
                                            occupations=result.get("occupations")))
        photos, related, books = await asyncio.gather(
            _commons_photos(session, commons), related_task,
            _books(session, result["title"]) if result.get("human") else asyncio.sleep(0, result=[]))
        if series and not related:
            related = await _similar_pages(session, lang, result["title"], people=bool(result.get("human")), types=kinds,
                                           occupations=result.get("occupations"))
            series = None
        songs, events = [], None
        if result.get("music"):  # musicians: songs (iTunes catalogue) and concerts (SerpAPI, cached for days)
            songs, events = await asyncio.gather(_songs(session, result.get("name") or result["title"]),
                                                 _events(result.get("name") or result["title"]))
        try:  # book covers shrunk ahead of time: they show with the page
            from lib import thumbs
            thumbs.warm([b["cover"] for b in books if b.get("cover")], (224, 336))
        except Exception:
            pass
        result["sections"] = await _sections(session, lang, result["title"])
        result.update({"photos": photos, "related": related, "related_kind": "series" if series else
                       ("people" if result.get("human") else ("similar" if kinds and related else "related")),
                       "related_types": kinds[:3], "books": books, "songs": songs})
        if events is not None:  # asked and answered (an empty list really means "no events")
            result.update({"events": events, "events_at": time.time()})
        elif result.get("music"):
            result["events_retry_at"] = time.time() + 6 * 3600  # budget / error: try again later
        await _store(cache_key, result)
    except Exception as e:
        print(f"[WIKI] extras error: {e}", flush=True)


async def _trigger_background_update_if_needed(query: str, lang: str | None = None):
    cache_key = _key(query)
    query = _clean_query(query)
    if cache_key in _in_flight:
        return
    await _init_db_once()
    async with get_db_connection() as conn:
        row = await conn.fetchrow("SELECT updated_at FROM knowledge_graph WHERE query = $1", cache_key)
        
        # If no row, or older than 3 days (3-4 days update logic), force a background fetch!
        if not row or (datetime.now() - row['updated_at']).days >= 3:
            _in_flight[cache_key] = asyncio.create_task(_do_fetch(query, force_network=True, prefer_lang=lang))

_exact_jobs: set[str] = set()


def fetch_article(query: str, lang: str, title: str, region: str | None = None) -> None:
    """Build the query's panel from one exact article (the one the search results link
    to), replacing a guess like "Uzi" -> the rifle when the results are about the rapper.
    Stored for this region only: another region's results may mean the other one."""
    key = f"{_key(query)}@{(region or 'global').lower()}"
    if key in _exact_jobs:
        return
    _exact_jobs.add(key)

    async def run():
        try:
            # The other meanings stay known (to switch again if the results change).
            alt = []
            for k in (key, _key(query)):
                row = await cached_raw(k)
                if row:
                    if row.get("qid"):
                        alt.append({"title": row.get("title"), "qid": row.get("qid"), "lang": row.get("lang") or lang})
                    alt += [{"title": c.get("title"), "qid": c.get("qid"), "lang": c.get("lang") or lang}
                            for c in row.get("candidates") or [] if c.get("qid")]
            seen, uniq = set(), []
            for a in alt:
                if a["qid"] not in seen and a.get("title") != title:
                    seen.add(a["qid"])
                    uniq.append(a)
            await _do_fetch(query, force_network=True, exact=(lang, title), store_key=key, alt=uniq[:4])
        finally:
            _exact_jobs.discard(key)

    asyncio.create_task(run())


def prewarm(query: str, lang: str | None = None) -> None:
    # Fire and forget the update check instantly
    if is_entity_query(query):
        asyncio.create_task(_trigger_background_update_if_needed(query, lang))

_localizing: set[str] = set()


async def _localize(cache_key: str, data: dict, lang: str):
    """The same entity in the site's language: that Wikipedia's article (title,
    intro, link) and Wikidata facts / short description with labels in `lang`.
    Stored next to the panel (data["by_lang"][lang])."""
    tag = f"{cache_key}|{lang}"
    if tag in _localizing or not data.get("qid"):
        return
    _localizing.add(tag)
    try:
        session = await _get_wiki_session()
        wd = await _fetch_wikidata_facts(data["qid"], session, lang)
        ent = await _json(session, "https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": data["qid"], "props": "sitelinks", "sitefilter": f"{lang}wiki",
            "format": "json"})
        title = (((ent or {}).get("entities", {}).get(data["qid"], {}).get("sitelinks") or {})
                 .get(f"{lang}wiki") or {}).get("title")
        loc = {"facts": wd.get("facts") or {}, "subtitle": wd.get("subtitle")}
        if title:
            page = await _json(session, f"https://{lang}.wikipedia.org/w/api.php", {
                "action": "query", "titles": title, "prop": "extracts", "exintro": "1", "explaintext": "1",
                "exsentences": "5", "format": "json", "redirects": "1"})
            pages = list(((page or {}).get("query") or {}).get("pages", {}).values())
            extract = (pages[0].get("extract") if pages else "") or ""
            if len(extract) >= 40:
                loc.update({"title": title, "extract": extract,
                            "url": f"https://{lang}.wikipedia.org/wiki/{title.replace(' ', '_')}",
                            "sections": await _sections(session, lang, title)})
        fresh = await cached_raw(cache_key) or data
        fresh.setdefault("by_lang", {})[lang] = loc
        await _store(cache_key, fresh)
    except Exception as e:
        print(f"[WIKI] localize error: {e}", flush=True)
    finally:
        _localizing.discard(tag)


async def cached_raw(cache_key: str) -> dict | None:
    import json
    async with get_db_connection() as conn:
        row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1", cache_key)
    return (json.loads(row) if isinstance(row, str) else row) if row else None


def localized(query: str, data: dict | None, lang: str | None) -> dict | None:
    """The panel in the site's language when known; otherwise as stored, and the
    site-language version is fetched in the background for the next time."""
    if not data or not lang:
        return data
    lang = lang.lower()[:2]
    if lang == (data.get("lang") or "")[:2]:
        return data
    loc = (data.get("by_lang") or {}).get(lang)
    if loc is None:
        asyncio.create_task(_localize(_key(query), dict(data), lang))
        return data
    return {**data, **{k: v for k, v in loc.items() if v}, "base_title": data.get("title")}


async def wait_inflight(query: str, timeout: float) -> None:
    """Give a lookup that started while the user was typing a moment to finish."""
    task = _in_flight.get(_key(query))
    if task is not None and not task.done():
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout)
        except Exception:
            pass


async def cached_summary(query: str, region: str | None = None) -> dict | None:
    """Knowledge panel from the database only (no network). Used inside the search response.
    A region's own choice (made from that region's results) comes first."""
    if not is_entity_query(query):
        return None
    key = _key(query)
    try:
        await _init_db_once()
        async with get_db_connection() as conn:
            row = None
            if region:
                row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1",
                                          f"{key}@{region.lower()}")
            if not row:
                row = await conn.fetchval("SELECT data FROM knowledge_graph WHERE query = $1", key)
    except Exception:
        return None
    if not row:
        return None
    import json
    data = json.loads(row) if isinstance(row, str) else row
    stale = data and data.get("events_at") and time.time() - data["events_at"] > 3 * 86400
    retry = data and data.get("music") and not data.get("events_at") and time.time() > (data.get("events_retry_at") or 0)
    if data and region and (stale or retry) and data.get("lang"):
        # A region's own panel (concert dates in it) is rebuilt every few days.
        fetch_article(query, data["lang"], data.get("base_title") or data["title"], region)
    if data and ("lang" not in data or "website" not in data or "types" not in data) and key not in _in_flight:
        # Stored before facts were localised: refetch once in the background.
        _in_flight[key] = asyncio.create_task(_do_fetch(query, force_network=True))
    return data if data and title_matches(query, data.get("title", "")) else None


async def fetch_wikipedia_summary(query: str) -> dict | None:
    if not is_entity_query(query):
        return None
    key = _key(query)
    query = _clean_query(query)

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

