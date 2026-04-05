import json
import asyncio
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib.db import get_db_connection, Database

async def setup_db():
    print("Preparing lightning-fast local dictionary table...")
    async with get_db_connection() as conn:
        # We index by word, and since words can be from many languages in Kaikki,
        # we index by lowercase word, and we store an array of definitions for it.
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS dictionary (
                word text PRIMARY KEY,
                data jsonb NOT NULL
            )
        """)

async def insert_batch(batch: dict):
    # 'batch' is a dict mapping word -> dictionary panel structure needed by frontend
    records = []
    for word, panel in batch.items():
        records.append((word.lower(), json.dumps(panel)))
        
    async with get_db_connection() as conn:
        await conn.executemany("""
            INSERT INTO dictionary (word, data) 
            VALUES ($1, $2::jsonb)
            ON CONFLICT (word) DO UPDATE SET data = EXCLUDED.data
        """, records)

async def main(jsonl_path: str):
    await Database.init_pool()
    await setup_db()
    
    print(f"Began absorbing data from: {jsonl_path}...")
    
    batch = {}
    total_processed = 0
    total_saved_words = 0
    
    # We read line by line seamlessly
    with open(jsonl_path, 'r', encoding='utf-8') as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
                
            total_processed += 1
            if total_processed % 500000 == 0:
                print(f"Scanned {total_processed} raw words... (Memory usage is fully stable)")
            
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
                
            word = item.get("word")
            if not word:
                continue
                
            pos = item.get("pos", "unknown")
            # Usually phonetic forms are inside "sounds"
            phonetic = ""
            if "sounds" in item:
                for sound in item["sounds"]:
                    if "ipa" in sound:
                        phonetic = sound["ipa"]
                        break
                        
            # Map meanings
            meanings = []
            for sense in item.get("senses", []):
                # We skip empty glosses or meta-senses
                if "glosses" not in sense:
                    continue
                
                definition = sense["glosses"][0]
                
                # Extract an example if available
                example = ""
                if "examples" in sense and len(sense["examples"]) > 0:
                    example = sense["examples"][0].get("text", "")
                    
                meanings.append({
                    "language": item.get("lang_code", "en"), # Adding language code to differentiate globally
                    "partOfSpeech": pos,
                    "definition": definition,
                    "example": example,
                    "synonyms": [] # Usually stored elsewhere in Kaikki, keeping it light
                })
                
            if not meanings:
                continue
                
            # If we already have the word in the batch, just append new meanings (due to multiple POS entries)
            word_key = word.lower()
            if word_key in batch:
                batch[word_key]["meanings"].extend(meanings)
                if not batch[word_key]["phonetic"]:
                    batch[word_key]["phonetic"] = phonetic
            else:
                batch[word_key] = {
                    "word": word,
                    "phonetic": phonetic,
                    "meanings": meanings
                }
                
            # Insert every 15,000 unique words to keep speed high and memory footprint practically zero
            if len(batch) >= 15000:
                await insert_batch(batch)
                total_saved_words += len(batch)
                print(f"-- Inserted {total_saved_words} cleaned words to DB --")
                batch.clear()

    # Final flush
    if batch:
        await insert_batch(batch)
        total_saved_words += len(batch)

    await Database.close_pool()
    print(f"FINISHED! Successfully dumped {total_saved_words} words into Rover!")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python import_kaikki.py <C:/.../kaikki.org-dictionary-all.jsonl>")
        sys.exit(1)
        
    path = sys.argv[1]
    asyncio.run(main(path))
