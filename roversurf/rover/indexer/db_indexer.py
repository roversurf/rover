import asyncio
import logging
from datetime import datetime
from lib.db import Database, get_db_connection
from lib.search_engine import index_page as es_index_page
from .processor import TextProcessor

logger = logging.getLogger(__name__)

class DBIndexer:
    def __init__(self):
        self.processor = TextProcessor()

    async def index_page(self, conn, page_id: int, url: str, title: str, description: str, content: str, crawled_at: datetime = None, price: float = None):
        """
        Indexes a single page into both Postgres inverted index and ElasticSearch.
        """
        # 1. Postgres Inverted Index
        text_to_index = f"{title} {content}"
        tokens = self.processor.process(text_to_index)
        
        term_freq = {}
        for token in tokens:
            if len(token) > 50:
                continue
            term_freq[token] = term_freq.get(token, 0) + 1
        
        if term_freq:
            await conn.execute("DELETE FROM page_word_frequency WHERE page_id = $1", page_id)
            words = sorted(list(term_freq.keys()))
            await conn.executemany("""
                INSERT INTO keywords (word) VALUES ($1) ON CONFLICT (word) DO NOTHING
            """, [(w,) for w in words])
            
            word_rows = await conn.fetch("SELECT id, word FROM keywords WHERE word = ANY($1)", words)
            word_to_id = {row['word']: row['id'] for row in word_rows}
            
            freq_data = [
                (page_id, word_to_id[token], freq)
                for token, freq in term_freq.items()
                if token in word_to_id
            ]
            
            if freq_data:
                await conn.executemany("""
                    INSERT INTO page_word_frequency (page_id, word_id, frequency)
                    VALUES ($1, $2, $3)
                """, freq_data)

        # 2. ElasticSearch Sync
        try:
            await es_index_page(
                page_id=page_id,
                url=url,
                title=title or "",
                description=description or "",
                content=content or "",
                crawled_at=crawled_at or datetime.now(),
                http_status=200,
                price=price
            )
        except Exception as e:
            logger.warning(f"Failed to sync page {page_id} to ElasticSearch: {e}")

    async def index_all(self):
        """
        Reads unindexed pages from DB and writes to both indices with high concurrency.
        """
        logger.info("Starting comprehensive indexing process (Postgres + ElasticSearch)...")
        
        # Calculate dynamic concurrency for indexing
        import os, subprocess
        try:
            mem_bytes = int(subprocess.check_output(['sysctl', '-n', 'hw.physmem'], stderr=subprocess.DEVNULL).strip())
        except Exception:
            try:
                with open('/proc/meminfo') as f:
                    mem_bytes = int(f.readline().split()[1]) * 1024
            except Exception:
                mem_bytes = 8 * 1024**3
        
        mem_gb = mem_bytes / (1024**3)
        # Perfect balance for 4 instances
        concurrency = min(int((mem_gb * 0.5 * 1024) / 10), 150) 
        logger.info(f"Indexer dynamic concurrency: {concurrency}")
        
        sem = asyncio.Semaphore(concurrency)
        total_processed = 0

        while True:
            async with get_db_connection() as conn:
                rows = await conn.fetch("""
                    SELECT p.id, p.url, p.title, p.description, p.content, p.crawled_at, p.price
                    FROM pages p
                    LEFT JOIN page_word_frequency pwf ON p.id = pwf.page_id
                    WHERE pwf.page_id IS NULL
                    LIMIT 3000
                """)
            
            if not rows:
                break

            logger.info(f"Processing batch of {len(rows)} pages... (Total so far: {total_processed})")
            
            async def indexed_worker(row):
                async with sem:
                    for attempt in range(3):
                        try:
                            async with get_db_connection() as worker_conn:
                                await self.index_page(
                                    worker_conn, 
                                    row['id'], 
                                    row['url'],
                                    row['title'],
                                    row['description'],
                                    row['content'],
                                    row['crawled_at'],
                                    row['price']
                                )
                            break
                        except Exception as e:
                            if "deadlock" in str(e).lower() and attempt < 2:
                                await asyncio.sleep(0.5 * (attempt + 1))
                                continue
                            logger.error(f"Error indexing page {row['id']}: {e}")
                            break

            tasks = [indexed_worker(row) for row in rows]
            await asyncio.gather(*tasks)
            total_processed += len(rows)
                    
        logger.info(f"Indexing and synchronization complete. Total items: {total_processed}")

async def main():
    await Database.init_pool()
    try:
        await DBIndexer().index_all()
    finally:
        await Database.close_pool()

if __name__ == "__main__":
    asyncio.run(main())
