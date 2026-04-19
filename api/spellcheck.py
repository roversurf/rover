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

    async def _get_best_candidate(self, word: str, lang_code: str) -> Optional[str]:
        """Finds the most similar word in the dictionary for a given language."""
        print(f"[SPELLCHECK] Finding candidate for word='{word}' lang='{lang_code}'", flush=True)
        async with get_db_connection() as conn:
            # Google-like: strict threshold 0.6 for high confidence
            query = """
                SELECT word, similarity(word, $2) as sim
                FROM dictionary 
                WHERE lang_code = $1 
                AND similarity(word, $2) >= 0.6
                ORDER BY sim DESC, ABS(LENGTH(word) - LENGTH($2)) ASC, word ASC
                LIMIT 1
            """
            row = await conn.fetchrow(query, lang_code, word)
            if row:
                print(f"[SPELLCHECK] Candidate Found: '{row['word']}' (sim: {row['sim']:.4f})", flush=True)
                return row['word']
            return None

    async def _is_valid_word(self, word: str, lang_code: str) -> bool:
        """Checks if a word exists exactly in the dictionary."""
        async with get_db_connection() as conn:
            query = "SELECT 1 FROM dictionary WHERE word = $1 AND lang_code = $2 LIMIT 1"
            row = await conn.fetchrow(query, word, lang_code)
            return row is not None

    async def check(self, query: str, lang_code: str) -> Optional[str]:
        """
        Google-like Spellchecker: High confidence, multi-word support.
        """
        print(f"[SPELLCHECK] Processing: '{query}' ({lang_code})", flush=True)
        if not query or not lang_code: return None

        q_clean = query.strip().lower()
        tokens = re.findall(r'\w+', q_clean)
        if not tokens: return None

        # Single word: strict check
        if len(tokens) == 1:
            word = tokens[0]
            if await self._is_valid_word(word, lang_code):
                print(f"[SPELLCHECK] Single word exact match.", flush=True)
                return None
            
            candidate = await self._get_best_candidate(word, lang_code)
            if candidate and candidate != word:
                print(f"[SPELLCHECK] Single word correction: '{word}' -> '{candidate}'", flush=True)
                return candidate
            
            print(f"[SPELLCHECK] No correction for single word.", flush=True)
            return None

        # Multi-word: check each token
        corrected_tokens = []
        any_changed = False
        
        for t in tokens:
            if await self._is_valid_word(t, lang_code):
                corrected_tokens.append(t)
            else:
                candidate = await self._get_best_candidate(t, lang_code)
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
