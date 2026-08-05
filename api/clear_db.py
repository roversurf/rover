import asyncio
import sys
import os

sys.path.append(os.path.abspath(os.path.dirname(__file__)))
from lib.db import get_db_connection

async def clear_cache():
    async with get_db_connection() as conn:
        await conn.execute("DELETE FROM text_translations WHERE translation LIKE '%detected_source_language%' OR translation LIKE '%\"translation\":%'")
        print("Cleared corrupted LLM json from postgres cache!")

asyncio.run(clear_cache())
