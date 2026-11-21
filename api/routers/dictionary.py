from fastapi import APIRouter, Query, HTTPException, Request
from lib.db import get_db_connection
from api.ai import generate_ai_response, _headers, _payload
import aiohttp
import json
import re
import os

TRANSLATION_API_KEY = os.getenv("TRANSLATION_API_KEY")
TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL")
TRANSLATION_URL = os.getenv("TRANSLATION_URL")

# --- Configuration Loading ---
_CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "configs", "api.config")
try:
    with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
        _API_CONFIG = json.load(f)
except Exception:
    _API_CONFIG = {}

AI_MAX_TOKENS_ENABLED = _API_CONFIG.get("ai", {}).get("max_tokens_enabled", False)
AI_MAX_TOKENS_VAL = 8192

def _get_auth_prefix(key: str) -> str:
    return "Key" if (key and ":" in key and len(key) > 40) else "Bearer"

def _is_prompt_style(url: str) -> bool:
    return url and ("fal.run" in url or "/any-llm" in url)

async def _translate_llm(prompt: str) -> str:
    """Translation through the LLM router (Groq / Gemini / OpenRouter / fal), no Commandra persona."""
    from lib import llm
    return (await llm.chat([{"role": "user", "content": prompt}], temperature=0.2, timeout=20)) or ""


router = APIRouter()

_RAW_PATTERNS = [
    (r"^what\s+does\s+(?:the\s+word\s+)?(?P<word>.+?)\s+mean\s*\??$", "en"),
    (r"^what\s+is\s+(?:the\s+)?meaning\s+of\s+(?:the\s+word\s+)?(?P<word>.+?)\s*\??$", "en"),
    (r"^what\s+is\s+(?P<word>\S+)\s*\??$", "en"),
    (r"^define\s+(?:the\s+word\s+)?(?P<word>.+?)$", "en"),
    (r"^(?P<word>.+?)\s+meaning$", "en"),
    (r"^(?P<word>.+?)\s+definition$", "en"),
    (r"^meaning\s+of\s+(?:the\s+word\s+)?(?P<word>.+?)$", "en"),
    (r"^definition\s+of\s+(?:the\s+word\s+)?(?P<word>.+?)$", "en"),

    # Turkish (tr)
    (r"^(?P<word>.+?)(?:\s+kelimesi)?\s+ne\s+demek\s*\??$", "tr"),
    (r"^(?P<word>.+?)(?:\s+kelimesi(?:nin)?)?\s+anlam[\u0131i](?:\s+nedir)?\s*\??$", "tr"),
    (r"^(?P<word>.+?)\s+nedir\s*\??$", "tr"),
    (r"^(?P<word>.+?)\s+ne\s+anlama\s+gelir\s*\??$", "tr"),

    # Spanish (es)
    (r"^qu[e\u00e9]\s+significa\s+(?:la\s+palabra\s+)?(?P<word>.+?)\s*\??$", "es"),
    (r"^significado\s+de\s+(?:la\s+palabra\s+)?(?P<word>.+?)$", "es"),
    (r"^definici[o\u00f3]n\s+de\s+(?:la\s+palabra\s+)?(?P<word>.+?)$", "es"),
    (r"^(?P<word>.+?)\s+significado$", "es"),

    # French (fr)
    (r"^que?\s+(?:veut\s+dire|signifie)\s+(?:le\s+mot\s+)?(?P<word>.+?)\s*\??$", "fr"),
    (r"^que?\s+signifie\s+(?:le\s+mot\s+)?(?P<word>.+?)\s*\??$", "fr"),
    (r"^c[\u2019']est\s+quoi\s+(?:le\s+mot\s+)?(?P<word>.+?)\s*\??$", "fr"),
    (r"^quel\s+est\s+le\s+sens\s+(?:du\s+mot\s+)?(?:de\s+)?(?P<word>.+?)\s*\??$", "fr"),
    (r"^signification\s+(?:du\s+mot\s+)?(?:de\s+)?(?P<word>.+?)$", "fr"),
    (r"^d[e\u00e9]finition\s+(?:du\s+mot\s+)?(?:de\s+)?(?P<word>.+?)$", "fr"),
    (r"^(?P<word>.+?)\s+signification$", "fr"),

    # German (de)
    (r"^was\s+bedeutet\s+(?:das\s+wort\s+)?(?P<word>.+?)\s*\??$", "de"),
    (r"^was\s+hei[s\u00df]t\s+(?:das\s+wort\s+)?(?P<word>.+?)\s*\??$", "de"),
    (r"^bedeutung\s+(?:des\s+wort(?:es|s)?\s+)?(?:von\s+)?(?P<word>.+?)$", "de"),
    (r"^(?P<word>.+?)\s+bedeutung$", "de"),

    # Italian (it)
    (r"^(?:cosa|che)\s+significa\s+(?:la\s+parola\s+)?(?P<word>.+?)\s*\??$", "it"),
    (r"^significato\s+(?:della\s+parola\s+)?(?:di\s+)?(?P<word>.+?)$", "it"),
    (r"^(?P<word>.+?)\s+significato$", "it"),

    # Portuguese (pt)
    (r"^o\s+que\s+significa\s+(?:a\s+palavra\s+)?(?P<word>.+?)\s*\??$", "pt"),
    (r"^significado\s+(?:da\s+palavra\s+)?(?:de\s+)?(?P<word>.+?)$", "pt"),
    (r"^(?P<word>.+?)\s+significado$", "pt"),

    # Russian (ru)
    (r"^\u0447\u0442\u043e\s+(?:\u0437\u043d\u0430\u0447\u0438\u0442|\u043e\u0437\u043d\u0430\u0447\u0430\u0435\u0442)\s+(?:\u0441\u043b\u043e\u0432\u043e\s+)?(?P<word>.+?)\s*\??$", "ru"),
    (r"^\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435\s+(?:\u0441\u043b\u043e\u0432\u0430\s+)?(?P<word>.+?)$", "ru"),
    (r"^(?P<word>.+?)\s+\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u0435$", "ru"),

    # Japanese (ja)
    (r"^(?P<word>.+?)\u306e\u610f\u5473\s*\??$", "ja"),
    (r"^(?P<word>.+?)\u3068\u306f\s*\??$", "ja"),
    (r"^(?P<word>.+?)\s*(?:\u3063\u3066\u4f55|\u3063\u3066\u306a\u306b)\s*\??$", "ja"),
    (r"^(?P<word>.+?)\s+\u610f\u5473$", "ja"),
    (r"^(?P<word>.+?)\u3068\u3044\u3046\u8a00\u8449\u306e\u610f\u5473\s*\??$", "ja"),

    # Korean (ko)
    (r"^(?P<word>.+?)\s*\ub73b$", "ko"),
    (r"^(?P<word>.+?)\s*\uc758\ubbf8$", "ko"),
    (r"^(?P<word>.+?)\s*\ub73b\uc774\s*(?:\ubfd0\uc57c|\ubfd0|\ubb34\uc5c7)\s*\??$", "ko"),
    (r"^(?P<word>.+?)(?:\uc774\ub780|\ub780)\s*\??$", "ko"),
    (r"^(?P<word>.+?)\ub77c\ub294\s+\ub2e8\uc5b4\uc758\s+\ub73b\s*\??$", "ko"),

    # Dutch (nl)
    (r"^wat\s+betekent\s+(?:het\s+woord\s+)?(?P<word>.+?)\s*\??$", "nl"),
    (r"^betekenis\s+van\s+(?:het\s+woord\s+)?(?P<word>.+?)$", "nl"),
    (r"^(?P<word>.+?)\s+betekenis$", "nl"),

    # Greek (el)
    (r"^\u03c4\u03b9\s+\u03c3\u03b7\u03bc\u03b1\u03af\u03bd\u03b5\u03b9\s+(?:\u03b7\s+\u03bb\u03ad\u03be\u03b7\s+)?(?P<word>.+?)\s*\??$", "el"),
    (r"^\u03c3\u03b7\u03bc\u03b1\u03c3\u03af\u03b1\s+(?:\u03c4\u03bf\u03c5\s+|\u03c4\u03b7\u03c2\s+)?(?:\u03bb\u03ad\u03be\u03b7\u03c2\s+)?(?P<word>.+?)$", "el"),

    # Polish (pl)
    (r"^co\s+(?:znaczy|oznacza)\s+(?:s\u0142owo\s+)?(?P<word>.+?)\s*\??$", "pl"),
    (r"^znaczenie\s+(?:s\u0142owa\s+)?(?P<word>.+?)$", "pl"),
    (r"^(?P<word>.+?)\s+znaczenie$", "pl"),

    # Czech (cs)
    (r"^co\s+znamen\u00e1\s+(?:slovo\s+)?(?P<word>.+?)\s*\??$", "cs"),
    (r"^v\u00fdznam\s+(?:slova\s+)?(?P<word>.+?)$", "cs"),
    (r"^(?P<word>.+?)\s+v\u00fdznam$", "cs"),

    # Indonesian (id)
    (r"^apa\s+(?:arti(?:nya)?|itu)\s+(?:kata\s+)?(?P<word>.+?)\s*\??$", "id"),
    (r"^arti\s+(?:kata\s+)?(?P<word>.+?)$", "id"),
    (r"^(?P<word>.+?)\s+artinya$", "id"),

    # Malay (ms)
    (r"^apa\s+(?:maksud|itu)\s+(?:perkataan\s+)?(?P<word>.+?)\s*\??$", "ms"),
    (r"^maksud\s+(?:perkataan\s+)?(?P<word>.+?)$", "ms"),
    (r"^(?P<word>.+?)\s+maksud$", "ms"),

    # Vietnamese (vi)
    (r"^(?:t\u1eeb\s+)?(?P<word>.+?)\s+(?:ngh\u0129a\s+l\u00e0\s+g\u00ec|l\u00e0\s+g\u00ec|c\u00f3\s+ngh\u0129a\s+g\u00ec)\s*\??$", "vi"),
    (r"^[y\u00fd]\s+ngh[\u0129i]a\s+c[u\u1ee7]a\s+(?:t\u1eeb\s+)?(?P<word>.+?)$", "vi"),

    # Thai (th)
    (r"^(?:\u0e04\u0e33\u0e27\u0e48\u0e32\s*)?(?P<word>.+?)\s*(?:\u0e41\u0e1b\u0e25\u0e27\u0e48\u0e32\u0e2d\u0e30\u0e44\u0e23|\u0e2b\u0e21\u0e32\u0e22\u0e04\u0e27\u0e32\u0e21\u0e27\u0e48\u0e32\u0e2d\u0e30\u0e44\u0e23|\u0e04\u0e37\u0e2d\u0e2d\u0e30\u0e44\u0e23)\s*\??$", "th"),
    (r"^\u0e04\u0e27\u0e32\u0e21\u0e2b\u0e21\u0e32\u0e22\u0e02\u0e2d\u0e07\s*(?:\u0e04\u0e33\u0e27\u0e48\u0e32\s*)?(?P<word>.+?)$", "th"),

    # Kurdish (ku)
    (r"^(?:peyva\s+)?(?P<word>.+?)\s+t\u00ea\s+\u00e7i\s+watey\u00ea\s*\??$", "ku"),
    (r"^wateya\s+(?:peyva\s+)?(?P<word>.+?)$", "ku"),
    (r"^(?P<word>.+?)\s+\u00e7i\s+ye\s*\??$", "ku"),
]

# Pre-compile all regex patterns once at module load
_PATTERNS = [(re.compile(p, re.IGNORECASE | re.UNICODE), lc) for p, lc in _RAW_PATTERNS]


def _extract_word_and_lang(query: str):
    """
    Scans the full query against keyword patterns in all 19 languages.
    Pre-processes quotation marks and guillemets before matching.
    Returns (extracted_word, user_language_code) or (None, None).
    """
    q = query.strip()
    q = re.sub(r'[\u00ab\u00bb\u201c\u201d\u201e\u201f\u300c\u300d\u300e\u300f]', '', q)
    q = q.strip()

    for compiled_re, lang_code in _PATTERNS:
        m = compiled_re.match(q)
        if m:
            word = m.group("word").strip()
            if word and len(word) <= 60:
                return word.lower(), lang_code
    return None, None


def _select_best_language(lang_groups: dict, hint_lang: str | None) -> str:
    if len(lang_groups) == 1:
        return list(lang_groups.keys())[0]

    # Keyword hint takes priority when available
    if hint_lang and hint_lang in lang_groups:
        return hint_lang

    best_lang = None
    best_score = -1

    for lang_code, rows in lang_groups.items():
        score = 0
        for row in rows:
            senses = row['senses']
            if isinstance(senses, str):
                senses = json.loads(senses)
            # Each sense contributes to the score
            score += len(senses) * 3
            # Phonetic transcription is a strong signal of a native entry
            if row['phonetic']:
                score += 5
            # Etymology indicates deep lexicographic coverage
            if row['etymology']:
                score += 3

        if score > best_score:
            best_score = score
            best_lang = lang_code

    return best_lang


def _should_show_bare(word: str, chosen_rows: list, word_lang: str, user_lang: str) -> bool:
    # Location: word's language must match user's language, or word is English
    if word_lang != user_lang and word_lang != "en":
        return False

    # Hard floor: under 7 characters never shows as bare word
    if len(word) < 8:
        return False

    # Aggregate stats across all POS entries for this language
    total_senses = 0
    total_def_len = 0
    has_etymology = False

    for row in chosen_rows:
        senses = row['senses']
        if isinstance(senses, str):
            senses = json.loads(senses)
        total_senses += len(senses)
        for s in senses:
            total_def_len += len(s.get("definition", ""))
        if row['etymology']:
            has_etymology = True

    # OR logic — any ONE of these is enough:
    if len(word) >= 8:
        return True
    if total_senses >= 2:
        return True
    if has_etymology and total_def_len >= 150:
        return True

    return False


def shorten_etymology(text: str) -> str:
    if not text:
        return ""
    match = re.search(
        r'(?:from|borrowed from|derived from|ultimately from)'
        r'\s+(?:a\s+variant\s+of\s+)?([A-Z][a-z]+(?:\s[A-Z][a-z]+)*)',
        text
    )
    if match:
        lang = match.group(1).strip()
        if lang not in ("A", "The", "Some"):
            return lang
    first = text.split('.')[0]
    return first[:57] + "..." if len(first) > 60 else first


# ─── Main dictionary endpoint ─────────────────────────────────────────────────
@router.get("/dictionary")
async def get_dictionary_definition(q: str = Query(..., min_length=1), request: Request = None):
    """
    Global smart dictionary endpoint.
    Two paths:
      A) Keyword query  – "merhaba ne demek", "what does hello mean" …
         Always shows the dictionary panel.
      B) Bare word       – "defenestration", "sesquipedalian" …
         Only shows if rare enough AND word's language matches
         user's Accept-Language (or word is English).
    """
    raw_query = q.strip()

    # Detect user's language from Accept-Language header
    accept_header = request.headers.get("accept-language", "en") if request else "en"
    user_lang = accept_header.split(",")[0].split("-")[0].split(";")[0].strip().lower()

    # Step 1 — keyword extraction across all 19 languages
    word, detected_lang = _extract_word_and_lang(raw_query)
    keyword_matched = word is not None

    # Step 2 — if no keyword, accept only 1-2 word bare lookups
    if not word:
        parts = raw_query.split()
        if len(parts) > 2:
            return {"found": False}
        word = raw_query.lower()
        detected_lang = None

    # Step 3 — database lookup
    async with get_db_connection() as conn:
        rows = await conn.fetch(
            "SELECT word, lang_code, pos, phonetic, etymology, senses "
            "FROM dictionary WHERE word = $1",
            word
        )

        if not rows:
            return {"found": False}

        # Step 4 — group results by language
        lang_groups: dict[str, list] = {}
        for row in rows:
            lang_groups.setdefault(row['lang_code'], []).append(row)

        # Step 5 — smart language selection
        chosen_lang = _select_best_language(lang_groups, detected_lang)
        chosen_rows = lang_groups[chosen_lang]

        # Step 6 — for bare words, enforce rarity + location check
        if not keyword_matched:
            if not _should_show_bare(word, chosen_rows, chosen_lang, user_lang):
                return {"found": False}

        # Step 7 — build response
        meanings = []
        phonetic = ""
        etymology = ""

        for row in chosen_rows:
            if not phonetic and row['phonetic']:
                phonetic = row['phonetic']
            if not etymology and row['etymology']:
                etymology = row['etymology']

            senses = row['senses']
            if isinstance(senses, str):
                senses = json.loads(senses)

            for s in senses:
                meanings.append({
                    "partOfSpeech": row['pos'],
                    "definition": s.get("definition", ""),
                    "example": s.get("examples", [""])[0] if s.get("examples") else "",
                    "synonyms": []
                })

        return {
            "word": word,
            "lang_code": chosen_lang,
            "detected_lang": detected_lang,
            "phonetic": phonetic,
            "etymology": shorten_etymology(etymology),
            "meanings": meanings,
            "available_languages": list(lang_groups.keys())
        }


# ─── Translation endpoint ─────────────────────────────────────────────────────
@router.get("/translate")
async def translate_word(q: str = Query(...), to: str = Query(...)):
    """
    Translates the given word into the target language.
    Checks DB cache first; otherwise falls back to AI.
    """
    word = q.strip().lower()
    target_lang = to.strip().capitalize()

    # 1. Check database cache first
    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            "SELECT translation FROM translations WHERE word = $1 AND target_lang = $2",
            word, target_lang
        )
        if row:
            return {"original": word, "target": target_lang, "translation": row["translation"]}

    prompt = (
        f"You are a professional translator. Provide only the exact translation "
        f"of the word '{word}' in '{target_lang}'. Do not add any explanations. "
        f"Do not ask questions. Just return the word or its two most common "
        f"equivalents. Do not use punctuation or quotes."
    )

    try:
        if os.getenv("TRANSLATION_PROVIDER", "").lower() == "fal" and TRANSLATION_API_KEY and TRANSLATION_MODEL and TRANSLATION_URL:
            # Custom translation provider specified in .env
            headers = {
                "Authorization": f"{_get_auth_prefix(TRANSLATION_API_KEY)} {TRANSLATION_API_KEY}",
                "Content-Type": "application/json"
            }
            if _is_prompt_style(TRANSLATION_URL):
                payload = {
                    "model": TRANSLATION_MODEL,
                    "prompt": prompt,
                    "temperature": 0.3
                }
            else:
                payload = {
                    "model": TRANSLATION_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3
                }
            if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
            
            async with aiohttp.ClientSession() as session:
                print(f"[Dictionary Translate] URL: {TRANSLATION_URL} | Payload: {json.dumps(payload)}")
                async with session.post(TRANSLATION_URL, headers=headers, json=payload) as resp:
                    print(f"[Dictionary Translate] Status: {resp.status}")
                    data = await resp.json(content_type=None)
                    print(f"[Dictionary Translate] Response: {json.dumps(data)}")
                    response = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
        else:
            # Fallback to the default AI engine
            raw_response = await _translate_llm(prompt)
            response = raw_response.strip()
        
        # Validation: Prevent saving garbage/repeated translations
        if response:
            # Check 1: Response shouldn't be absurdly long
            if len(response) > 500:
                print(f"[Translate] Warning: Response too long ({len(response)} chars), not saving to DB")
                response = word  # Fallback to original word
            
            # Check 2: Detect repetitive patterns (same word repeated many times)
            words_in_response = response.split()
            if len(words_in_response) > 10:
                word_counts = {}
                for w in words_in_response:
                    word_counts[w] = word_counts.get(w, 0) + 1
                max_repetition = max(word_counts.values()) if word_counts else 0
                if max_repetition > 5:
                    print(f"[Translate] Warning: Detected repetitive pattern (max rep: {max_repetition}), not saving to DB")
                    response = word  # Fallback to original word
            
            # Check 3: Only save if validation passed
            if len(response) <= 500:
                async with get_db_connection() as conn:
                    await conn.execute(
                        """INSERT INTO translations (word, target_lang, translation) 
                           VALUES ($1, $2, $3) ON CONFLICT (word, target_lang) DO NOTHING""",
                        word, target_lang, response
                    )

        return {"original": word, "target": target_lang, "translation": response}
    except Exception as e:
        print(f"[Translate] Error: {e}")
        raise HTTPException(status_code=500, detail="Translation service error")
