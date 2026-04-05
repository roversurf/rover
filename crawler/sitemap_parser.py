from bs4 import BeautifulSoup
from .fetcher import AsyncFetcher
import logging
import asyncio

logger = logging.getLogger(__name__)

class SitemapParser:
    def __init__(self, fetcher: AsyncFetcher):
        self.fetcher = fetcher

    async def get_urls(self, sitemap_url: str) -> list[str]:
        """
        Fetches and parses a sitemap XML to extract URLs.
        Recursively fetches sitemaps from sitemap index files.
        """
        urls = set()
        logger.info(f"Fetching sitemap: {sitemap_url}")
        content = await self.fetcher.fetch(sitemap_url)
        
        if not content:
            return []

        try:
            # Use lxml for speed if available, else xml
            soup = BeautifulSoup(content, 'xml')
            
            # Handle Sitemap Index (nested sitemaps)
            sitemap_tags = soup.find_all('sitemap')
            if sitemap_tags:
                logger.info(f"Found sitemap index at {sitemap_url} with {len(sitemap_tags)} sitemaps.")
                tasks = []
                for sm in sitemap_tags:
                    loc = sm.find('loc')
                    if loc and loc.text:
                        sub_sitemap_url = loc.text.strip()
                        tasks.append(self.get_urls(sub_sitemap_url))
                
                # Setup recursive fetching with gathering
                results = await asyncio.gather(*tasks, return_exceptions=True)
                for res in results:
                    if isinstance(res, list):
                        urls.update(res)
            
            # Extract standard URLs
            url_tags = soup.find_all('url')
            if url_tags:
                count = 0
                for url_tag in url_tags:
                    loc = url_tag.find('loc')
                    if loc and loc.text:
                        urls.add(loc.text.strip())
                        count += 1
                logger.info(f"Extracted {count} URLs from {sitemap_url}")
            
            return list(urls)

        except Exception as e:
            logger.error(f"Error parsing sitemap {sitemap_url}: {e}")
            return list(urls)
