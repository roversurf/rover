from fastapi import APIRouter, Query, HTTPException
from lib.db import get_db_connection
from api.ai import generate_ai_response, _headers, _payload
import aiohttp
import os
import json
import re

TRANSLATION_API_KEY = os.getenv("TRANSLATION_API_KEY")
TRANSLATION_MODEL = os.getenv("TRANSLATION_MODEL", "llama-3.3-70b-versatile")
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

def clean_json_response(text: str):
    try:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        json_str = match.group(0) if match else text
        # Try patching unescaped newlines that typically break strictly-typed loads
        json_str_patched = re.sub(r'(?<!\\)\n', r'\\n', json_str)
        return json.loads(json_str_patched, strict=False)
    except Exception:
        # Fallback to extreme regex extraction if JSON is cut-off/malformed
        lang = "Unknown"
        lang_match = re.search(r'"detected_source_language"\s*:\s*"([^"]+)"', text)
        if lang_match:
            lang = lang_match.group(1)
            
        trans = text.strip()
        trans_match = re.search(r'"translation"\s*:\s*"(.*)', text, re.DOTALL)
        if trans_match:
            trans = trans_match.group(1)
            # Slice off trailing JSON closures if the model finished
            trans = re.sub(r'"\s*\}\s*$', '', trans)
            # Slice off trailing quote if it was cut off mid-word but ended with a quote
            trans = re.sub(r'"\s*$', '', trans)
            trans = trans.replace('\\n', '\n').strip()
            
        return {"detected_source_language": lang, "translation": trans}

from pydantic import BaseModel
from typing import List

class BatchTranslateRequest(BaseModel):
    texts: List[str]
    tl: str
    speed: str = "Standard"

@router.post("/translate/batch")
async def translate_batch(req: BatchTranslateRequest):
    if not req.texts:
        return {"translations": []}

    prompt = (
        f"You are a professional translator. Translate the following JSON array of text snippets into {req.tl}. "
        f"Return ONLY a raw, valid JSON array of strings in the exact same order. "
        f"DO NOT include markdown formatting, conversational text, or any keys, just the array like [\"trans1\", \"trans2\"].\n\n"
        f"{json.dumps(req.texts, ensure_ascii=False)}"
    )

    try:
        if os.getenv("TRANSLATION_PROVIDER", "").lower() == "fal" and TRANSLATION_API_KEY and TRANSLATION_URL:
            headers = {
                "Authorization": f"{_get_auth_prefix(TRANSLATION_API_KEY)} {TRANSLATION_API_KEY}",
                "Content-Type": "application/json"
            }
            if _is_prompt_style(TRANSLATION_URL):
                payload = {"model": TRANSLATION_MODEL, "prompt": prompt, "temperature": 0.2}
            else:
                payload = {"model": TRANSLATION_MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2}
            
            async with aiohttp.ClientSession() as session:
                async with session.post(TRANSLATION_URL, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    raw_response = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                    parsed = clean_json_response(raw_response)
        else:
            raw_response = await _translate_llm(prompt)
            parsed = clean_json_response(raw_response.strip())

        if isinstance(parsed, list):
            # Pad or truncate to match length
            if len(parsed) < len(req.texts):
                parsed += req.texts[len(parsed):]
            return {"translations": parsed[:len(req.texts)]}
        else:
            return {"translations": req.texts} # Fallback to original if AI fails to return array
    except Exception as e:
        print(f"[Batch Translate] Error: {e}")
        return {"translations": req.texts}

@router.get("/translate/text")
async def translate_text(
    q: str = Query("", description="Text to translate"),
    sl: str = Query("auto", description="Source Language"),
    tl: str = Query(..., description="Target Language")
):
    """
    Endpoint for translating text with DB caching and language detection.
    """
    text = q.strip()
    if not text:
        return {"original": "", "detected_source_language": "Unknown", "target_lang": tl, "translation": ""}

    # Check database cache first
    async with get_db_connection() as conn:
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS text_translations (
                source_text text,
                target_lang text,
                detected_lang text,
                translation text,
                PRIMARY KEY (source_text, target_lang)
            )
        ''')
        row = await conn.fetchrow(
            "SELECT translation, detected_lang FROM text_translations WHERE source_text = $1 AND target_lang = $2",
            text, tl
        )
        if row:
            return {
                "original": text,
                "detected_source_language": row["detected_lang"],
                "target_lang": tl,
                "translation": row["translation"]
            }

    if sl.lower() == "auto":
        source_instruction = "Auto-detect the source language of the provided text."
    else:
        source_instruction = f"The source language is {sl}."

    prompt = (
        f"You are a professional, highly accurate translator. "
        f"{source_instruction} Translate the following text into {tl}. "
        f"Return ONLY a raw, valid JSON object with the following keys:\n"
        f'"detected_source_language": (String) The English name of the source language (e.g., "Turkish", "English"). If unrecognized, write "Unknown".\n'
        f'"translation": (String) The accurately translated text.\n'
        f"DO NOT wrap the JSON in markdown blocks like ```json. Do not include any other conversational text.\n\n"
        f"TEXT TO TRANSLATE:\n{text}"
    )

    try:
        response_json = {}
        if os.getenv("TRANSLATION_PROVIDER", "").lower() == "fal" and TRANSLATION_API_KEY and TRANSLATION_URL:
            headers = {
                "Authorization": f"{_get_auth_prefix(TRANSLATION_API_KEY)} {TRANSLATION_API_KEY}",
                "Content-Type": "application/json"
            }
            if _is_prompt_style(TRANSLATION_URL):
                payload = {
                    "model": TRANSLATION_MODEL,
                    "prompt": prompt,
                    "temperature": 0.2
                }
            else:
                payload = {
                    "model": TRANSLATION_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2
                }
            if AI_MAX_TOKENS_ENABLED: payload["max_tokens"] = AI_MAX_TOKENS_VAL
            
            async with aiohttp.ClientSession() as session:
                print(f"[Text Translate] URL: {TRANSLATION_URL} | Payload: {json.dumps(payload)}")
                async with session.post(TRANSLATION_URL, headers=headers, json=payload) as resp:
                    print(f"[Text Translate] Status: {resp.status}")
                    data = await resp.json(content_type=None)
                    print(f"[Text Translate] Response: {json.dumps(data)}")
                    raw_response = (data.get("output") or data.get("choices", [{}])[0].get("message", {}).get("content") or "").strip()
                    response_json = clean_json_response(raw_response)
        else:
            raw_response = await _translate_llm(prompt)
            response_json = clean_json_response(raw_response.strip())

        translated_text = response_json.get("translation", "")
        detected_lang = response_json.get("detected_source_language", "Unknown")

        # Save to cache
        if translated_text:
            async with get_db_connection() as conn:
                await conn.execute(
                    """INSERT INTO text_translations (source_text, target_lang, detected_lang, translation) 
                       VALUES ($1, $2, $3, $4) ON CONFLICT (source_text, target_lang) DO NOTHING""",
                    text, tl, detected_lang, translated_text
                )

        return {
            "original": text,
            "detected_source_language": detected_lang,
            "target_lang": tl,
            "translation": translated_text
        }
    except Exception as e:
        print(f"[Text Translate] Error: {e}")
        raise HTTPException(status_code=500, detail="Translation service error")
