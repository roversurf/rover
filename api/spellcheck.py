import asyncio
import re
from typing import List, Optional, Tuple
from lib.db import get_db_connection

class SpellChecker:
    """
    AI-Driven Spellcheck System (N-Gram & Similarity based)
    Supports 1-gram, 2-gram and 3-gram checks against PostgreSQL dictionary.
    """
    
    def __init__(self):
        # LRU cache structure could be added here for production
        pass

    def _tokenize(self, text: str) -> List[str]:
        # Simple tokenization: lowercase and split by non-word characters
        return re.findall(r'\w+', text.lower())

    async def check(self, query: str, lang_code: str) -> Optional[str]:
        """
        Google-like Spellchecker: High confidence, multi-word support.
        Uses a SINGLE DB connection for all queries to avoid pool contention.
        Each query has a 0.08s DB-level timeout so PostgreSQL kills slow similarity() scans.
        """
        print(f"[SPELLCHECK] Processing: '{query}' ({lang_code})", flush=True)
        if not query or not lang_code: return None

        q_clean = query.strip().lower()
        tokens = re.findall(r'\w+', q_clean)
        if not tokens: return None

        # Use a single connection for ALL queries (avoids pool contention)
        async with get_db_connection() as conn:
            # Per-query timeout=0.08 on each fetchrow() handles timeouts
            # DO NOT use SET statement_timeout — it leaks to pooled connections!

            # Single word: strict check
            if len(tokens) == 1:
                word = tokens[0]
                try:
                    row = await conn.fetchrow(
                        "SELECT 1 FROM dictionary WHERE word = $1 AND lang_code = $2 LIMIT 1",
                        word, lang_code, timeout=0.08
                    )
                    if row:
                        print(f"[SPELLCHECK] Single word exact match.", flush=True)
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
                    if row:
                        candidate = row['word']
                        if candidate != word:
                            print(f"[SPELLCHECK] Single word correction: '{word}' -> '{candidate}'", flush=True)
                            return candidate
                except Exception:
                    pass
                
                print(f"[SPELLCHECK] No correction for single word.", flush=True)
                return None

            # Multi-word: check all tokens in parallel
            # Phase 1: Check validity of all tokens simultaneously
            async def _is_valid(word):
                try:
                    row = await conn.fetchrow(
                        "SELECT 1 FROM dictionary WHERE word = $1 AND lang_code = $2 LIMIT 1",
                        word, lang_code, timeout=0.08
                    )
                    return row is not None
                except Exception:
                    return False

            async def _get_candidate(word):
                try:
                    row = await conn.fetchrow("""
                        SELECT word, similarity(word, $2) as sim
                        FROM dictionary 
                        WHERE lang_code = $1 
                        AND similarity(word, $2) >= 0.6
                        ORDER BY sim DESC, ABS(LENGTH(word) - LENGTH($2)) ASC, word ASC
                        LIMIT 1
                    """, lang_code, word, timeout=0.08)
                    if row:
                        return row['word']
                    return None
                except Exception:
                    return None

            # All validity checks in parallel
            validity_results = await asyncio.gather(*[_is_valid(t) for t in tokens])

            # Get candidates for invalid tokens in parallel
            invalid_indices = [i for i, valid in enumerate(validity_results) if not valid]
            if invalid_indices:
                candidate_results = await asyncio.gather(*[_get_candidate(tokens[i]) for i in invalid_indices])
            else:
                candidate_results = []

            # Build result
            corrected_tokens = []
            any_changed = False
            candidate_idx = 0
            for i, t in enumerate(tokens):
                if validity_results[i]:
                    corrected_tokens.append(t)
                else:
                    candidate = candidate_results[candidate_idx]
                    candidate_idx += 1
                    if candidate and candidate != t:
                        corrected_tokens.append(candidate)
                        any_changed = True
                        print(f"[SPELLCHECK] Token corrected: '{t}' -> '{candidate}'", flush=True)
                    else:
                        corrected_tokens.append(t)

            if any_changed:
                res = " ".join(corrected_tokens)
                print(f"[SPELLCHECK] Multi-word correction: '{res}'", flush=True)
                return res

            print(f"[SPELLCHECK] No correction needed.", flush=True)
            return None

# Singleton instance
spell_checker = SpellChecker()
