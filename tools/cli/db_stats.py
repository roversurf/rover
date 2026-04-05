import asyncio
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from lib.db import get_db_connection

async def get_stats():
    async with get_db_connection() as conn:
        pages = await conn.fetchval("SELECT COUNT(*) FROM pages")
        images = await conn.fetchval("SELECT COUNT(*) FROM images")
        videos = await conn.fetchval("SELECT COUNT(*) FROM videos")
        keywords = await conn.fetchval("SELECT COUNT(*) FROM keywords")
        
        print("\n--- ROVER ENGINE STATISTICS ---")
        print(f"Total Pages:      {pages}")
        print(f"Total Images:     {images}")
        print(f"Total Videos:     {videos}")
        print(f"Unique Keywords:  {keywords}")
        print("-" * 32)
        
        print("\n--- RECENTLY INDEXED (LAST 10) ---")
        recent = await conn.fetch("SELECT url, title FROM pages ORDER BY crawled_at DESC LIMIT 10")
        for i, row in enumerate(recent, 1):
            print(f"{i}. {row['title']} - {row['url']}")
        print("-" * 32 + "\n")

if __name__ == "__main__":
    asyncio.run(get_stats())
