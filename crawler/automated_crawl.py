import asyncio
import logging
import os
import sys

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crawler.spider import Spider
from crawler.config_manager import ConfigManager
from indexer.db_indexer import DBIndexer
from lib.search_engine import ensure_index

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s]: %(message)s",
    handlers=[logging.FileHandler("logs/crawler.log"), logging.StreamHandler()]
)

logger = logging.getLogger("AutomatedCrawler")
config = ConfigManager()

async def run_crawl_cycle():
    logger.info("--- Starting Broad Crawl Cycle ---")
    
    # Step 1: Ensure ElasticSearch index
    try:
        await ensure_index()
    except Exception as e:
        logger.warning(f"ES init warning: {e}")
    
    # Step 2: Catch-up indexing for any un-indexed pages already in DB
    logger.info("Running catch-up indexing...")
    indexer = DBIndexer()
    await indexer.index_all()
    
    # Step 3: Start the spider — reads concurrency & max_pages from crawler.yaml
    seeds = config.seeds
    if not seeds:
        logger.warning("No seeds found in seeds.txt!")
        return
    
    spider = Spider(start_urls=seeds)
    await spider.run()
    logger.info("Cycle completed. Sleeping.")

async def main():
    while True:
        try:
            await run_crawl_cycle()
        except Exception as e:
            logger.error(f"Crawl cycle failed: {e}")
        
        # Restart cycle immediately with a small safety delay
        await asyncio.sleep(10)

if __name__ == "__main__":
    logger.info("Rover Crawler System Initialized.")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Crawler stopped.")
