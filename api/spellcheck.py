import asyncio
import re
import aiohttp
import urllib.parse
from typing import List, Optional
from lib.db import get_db_connection


class SpellChecker:
    """
    Hybrid Spellcheck: Races 3 providers in parallel, returns the first valid correction.
    1. Internal DB (pg_trgm similarity) — existing system
    2. LanguageTool API (free, 30+ languages including Turkish)
    3. DuckDuckGo Suggest (first suggestion as correction)
    
    "Showing results for X, search instead for Y" behavior is handled by the frontend.
    """

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r'\w+', text.lower())

    # ── Provider 1: Internal DB ────────────────────────────────────────────────
    async def _check_internal(self, query: str, lang_code: str) -> Optional[str]:
        """Original pg_trgm similarity based spellcheck."""
        try:
            q_clean = query.strip().lower()
            tokens = re.findall(r'\w+', q_clean)
            if not tokens:
                return None

            async with get_db_connection() as conn:
                if len(tokens) == 1:
                    word = tokens[0]
                    # Exact match → no correction needed
                    try:
                        row = await conn.fetchrow(
                            "SELECT 1 FROM dictionary WHERE word = $1 AND lang_code = $2 LIMIT 1",
                            word, lang_code, timeout=0.08
                        )
                        if row:
                            return None
                    except Exception:
                        return None

                    try:
                        row = await conn.fetchrow("""
                            SELECT word, similarity(word, $2) as sim
                            FROM dictionary 
                            WHERE lang_code = $1 
                            AND similarity(word, $2) >= 0.6
                            ORDER BY sim DESC, ABS(LENGTH(word) - LENGTH($2)) ASC, word ASC
                            LIMIT 1
                        """, lang_code, word, timeout=0.08)
                        if row and row['word'] != word:
                            return row['word']
                    except Exception:
                        pass
                    return None

                # Multi-word
                async def _is_valid(w):
                    try:
                        row = await conn.fetchrow(
                            "SELECT 1 FROM dictionary WHERE word = $1 AND lang_code = $2 LIMIT 1",
                            w, lang_code, timeout=0.08
                        )
                        return row is not None
                    except Exception:
                        return False

                async def _get_candidate(w):
                    try:
                        row = await conn.fetchrow("""
                            SELECT word, similarity(word, $2) as sim
                            FROM dictionary 
                            WHERE lang_code = $1 
                            AND similarity(word, $2) >= 0.6
                            ORDER BY sim DESC, ABS(LENGTH(word) - LENGTH($2)) ASC, word ASC
                            LIMIT 1
                        """, lang_code, w, timeout=0.08)
                        return row['word'] if row else None
                    except Exception:
                        return None

                validity = await asyncio.gather(*[_is_valid(t) for t in tokens])
                invalid_idx = [i for i, v in enumerate(validity) if not v]
                if not invalid_idx:
                    return None

                candidates = await asyncio.gather(*[_get_candidate(tokens[i]) for i in invalid_idx])
                corrected = list(tokens)
                changed = False
                for ci, idx in enumerate(invalid_idx):
                    if candidates[ci] and candidates[ci] != tokens[idx]:
                        corrected[idx] = candidates[ci]
                        changed = True

                return " ".join(corrected) if changed else None

        except Exception:
            return None

    # ── Provider 2: LanguageTool API ──────────────────────────────────────────
    async def _check_languagetool(self, session: aiohttp.ClientSession, query: str, lang_code: str) -> Optional[str]:
        """Free LanguageTool API — Turkish & 30+ languages."""
        try:
            # Map lang_code to LanguageTool format
            lt_lang_map = {
                "tr": "tr", "en": "en-US", "de": "de-DE", "fr": "fr-FR",
                "es": "es-ES", "it": "it-IT", "nl": "nl-NL", "pt": "pt-BR",
                "ru": "ru-RU", "pl": "pl-PL", "ar": "ar",
            }
            lt_lang = lt_lang_map.get(lang_code, "en-US")

            url = "https://api.languagetool.org/v2/check"
            data = {"text": query, "language": lt_lang}

            async with session.post(url, data=data, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
                if resp.status != 200:
                    return None
                result = await resp.json(content_type=None)

            matches = result.get("matches", [])
            if not matches:
                return None

            # Apply corrections in reverse order to preserve offsets
            corrected = list(query)
            for match in sorted(matches, key=lambda m: m["offset"], reverse=True):
                replacements = match.get("replacements", [])
                if not replacements:
                    continue
                best = replacements[0]["value"]
                offset = match["offset"]
                length = match["length"]
                corrected[offset:offset + length] = list(best)

            corrected_str = "".join(corrected).strip()
            if corrected_str.lower() != query.strip().lower():
                return corrected_str
            return None

        except Exception:
            return None

    # ── Provider 3: DuckDuckGo Suggest ────────────────────────────────────────
    async def _check_ddg(self, session: aiohttp.ClientSession, query: str) -> Optional[str]:
        """Use DDG's first suggest as a correction hint."""
        try:
            url = f"https://duckduckgo.com/ac/?q={urllib.parse.quote(query)}&type=list"
            headers = {"User-Agent": "Mozilla/5.0"}
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=1.5)) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
                if not (isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list)):
                    return None
                suggestions = data[1]
                if not suggestions:
                    return None
                first = suggestions[0].strip().lower()
                # Only accept if it's meaningfully different (not just a prefix completion)
                q_lower = query.strip().lower()
                if first != q_lower and not first.startswith(q_lower + " ") and first != q_lower + "s":
                    return suggestions[0].strip()
                return None
        except Exception:
            return None

    # ── Race All Providers ─────────────────────────────────────────────────────
    async def check(self, query: str, lang_code: str) -> Optional[str]:
        """
        Race 3 spellcheck providers in parallel.
        Returns the first valid correction, or None if no correction found.
        """
        print(f"[SPELLCHECK] Processing: '{query}' ({lang_code})", flush=True)
        if not query or not lang_code:
            return None

        q_clean = query.strip()

        async with aiohttp.ClientSession() as session:
            tasks = [
                asyncio.create_task(self._check_internal(q_clean, lang_code)),
                asyncio.create_task(self._check_languagetool(session, q_clean, lang_code)),
                asyncio.create_task(self._check_ddg(session, q_clean)),
            ]
            provider_names = ["internal", "languagetool", "ddg"]

            correction = None
            pending = set(tasks)

            while pending:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    idx = tasks.index(task)
                    try:
                        result = task.result()
                        if result and result.strip().lower() != q_clean.lower():
                            print(f"[SPELLCHECK] Corrected by {provider_names[idx]}: '{q_clean}' → '{result}'", flush=True)
                            correction = result
                            # Cancel remaining tasks
                            for p in pending:
                                p.cancel()
                            pending.clear()
                            break
                    except Exception:
                        pass

            if not correction:
                print(f"[SPELLCHECK] No correction found.", flush=True)
            return correction


# Singleton instance
spell_checker = SpellChecker()
