"""
Roverbot — Autonomous Search Engine Crawler
==========================================
The primary background agent for the search engine. 
Handles continuous crawling, content cleaning, and index synchronization.

Usage:
  python tools/roverbot.py                    # Continuous mode, default
  python tools/roverbot.py --once             # Single cycle
  python tools/roverbot.py --start-from 50000 # Resume crawling from page offset 50000
  python tools/roverbot.py --id 2             # Run as instance #2 (for multi-instance)
"""
import asyncio
import os
import sys
import signal
import logging
import time
import argparse
from datetime import datetime, timedelta

# Add project root to path for imports
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, PROJECT_ROOT)
os.chdir(PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv()

from lib.db import Database, get_db_connection
from lib.search_engine import ensure_index, close_es_client
from crawler.spider import Spider
from crawler.config_manager import ConfigManager
from indexer.db_indexer import DBIndexer

# --- LOG ROTATION ---
from lib.log_rotation import rotate_log
os.makedirs("logs", exist_ok=True)
rotate_log("logs/bot.log")

# Professional Logging Setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("logs/bot.log"),
        logging.StreamHandler()
    ],
)
logger = logging.getLogger("Roverbot")

def print_banner():
    banner = r"""
    ____________________________________________________
    |                                                  |
    |                R O V E R B O T                   |
    |      Autonomous Content Retrieval Engine         |
    |__________________________________________________|
    """
    print(banner)

async def run_crawl_cycle(config: ConfigManager, start_from: int = 0, instance_id: int = 1):
    cycle_start = time.time()
    logger.info(f"=== STARTING AUTONOMOUS CRAWL CYCLE [Instance #{instance_id}] ===")
    
    # 1. Infrastructure Readiness
    logger.info("Initializing search infrastructure...")
    try:
        await ensure_index()
    except Exception as e:
        logger.error(f"Failed to verify ElasticSearch index: {e}")
        return

    # 2. Catch-up Indexing AND Spider run IN PARALLEL
    seeds = config.seeds
    if not seeds:
        logger.error("No seed URLs found in crawler/configs/seeds.txt. Standing by.")
        return

    # Database state before crawl
    async with get_db_connection() as conn:
        before_count = await conn.fetchval("SELECT COUNT(*) FROM pages")
    
    logger.info(f"[Instance #{instance_id}] Targeting {len(seeds)} seed domains. DB has {before_count} pages. start_from={start_from}")
    
    # Fire BOTH indexer and spider at the same time — fully parallel
    indexer = DBIndexer()
    indexer_task = asyncio.create_task(indexer.index_all())
    logger.info(f"[Instance #{instance_id}] Background indexer started (parallel with spider)")

    spider = Spider(start_urls=seeds)
    spider_task = asyncio.create_task(spider.run())
    logger.info(f"[Instance #{instance_id}] Spider started (parallel with indexer)")

    # Wait for BOTH to finish (they run simultaneously)
    results = await asyncio.gather(indexer_task, spider_task, return_exceptions=True)
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            task_name = "Indexer" if i == 0 else "Spider"
            logger.error(f"[Instance #{instance_id}] {task_name} error: {result}")
    
    # 3. Cycle Completion Status
    async with get_db_connection() as conn:
        after_count = await conn.fetchval("SELECT COUNT(*) FROM pages")
    
    elapsed = time.time() - cycle_start
    new_pages = after_count - before_count
    
    logger.info("-" * 50)
    logger.info(f"[Instance #{instance_id}] CYCLE COMPLETED in {elapsed/60:.2f} minutes")
    logger.info(f"[Instance #{instance_id}] STATISTICS: {before_count} -> {after_count} (+{new_pages} new pages)")
    logger.info("-" * 50)

async def main():
    parser = argparse.ArgumentParser(description="Roverbot: Autonomous Search Engine Crawler")
    parser.add_argument("--once", action="store_true", help="Run once and exit")
    parser.add_argument("--start-from", type=int, default=0, help="Page offset to resume from (e.g. 100000)")
    parser.add_argument("--id", type=int, default=1, help="Instance ID for multi-instance runs (e.g. 1, 2, 3)")
    args = parser.parse_args()

    print_banner()
    config = ConfigManager()

    shutdown_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _signal_handler():
        logger.info("Shutdown signal received. Finishing current cycle...")
        shutdown_event.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _signal_handler)

    await Database.init_pool()

    try:
        if args.once:
            logger.info(f"Running in Single-Cycle mode (--once). Instance #{args.id}")
            await run_crawl_cycle(config, start_from=args.start_from, instance_id=args.id)
        else:
            logger.info(f"Running in Continuous Autonomous mode. Instance #{args.id}")
            while not shutdown_event.is_set():
                await run_crawl_cycle(config, start_from=args.start_from, instance_id=args.id)

                if shutdown_event.is_set():
                    break
                logger.info(f"[Instance #{args.id}] Cycle done. Restarting in 10 seconds...")
                try:
                    await asyncio.wait_for(shutdown_event.wait(), timeout=10)
                except asyncio.TimeoutError:
                    pass

    except Exception as e:
        logger.critical(f"Roverbot crashed due to unhandled exception: {e}")
    finally:
        logger.info("Cleaning up resources...")
        await close_es_client()
        await Database.close_pool()
        logger.info("Roverbot offline.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
