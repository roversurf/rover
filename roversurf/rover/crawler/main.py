import asyncio
import logging
import sys
import os

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crawler.spider import Spider

os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s]: %(message)s",
    handlers=[logging.FileHandler("logs/crawler.log"), logging.StreamHandler()]
)

async def main():
    if len(sys.argv) < 2:
        print("Usage: python -m crawler.main <url1> [url2 ...]")
        return

    start_urls = sys.argv[1:]
    spider = Spider(start_urls, max_pages=50)
    await spider.run()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nCrawl stopped by user.")
