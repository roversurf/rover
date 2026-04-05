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
        if TRANSLATION_API_KEY and TRANSLATION_URL:
            headers = {
                "Authorization": f"Bearer {TRANSLATION_API_KEY}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": TRANSLATION_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2
            }
            async with aiohttp.ClientSession() as session:
                async with session.post(TRANSLATION_URL, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    raw_response = data["choices"][0]["message"]["content"].strip()
                    response_json = clean_json_response(raw_response)
        else:
            raw_response = await generate_ai_response(prompt)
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
