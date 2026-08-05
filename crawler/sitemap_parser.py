import time
import logging
import asyncio
from bs4 import BeautifulSoup
from .fetcher import AsyncFetcher

logger = logging.getLogger(__name__)


class SitemapParser:
    def __init__(self, fetcher: AsyncFetcher):
        self.fetcher = fetcher
        self._lastmod_cache: dict[str, float] = {}

    async def get_urls(self, sitemap_url: str, min_lastmod: float | None = None) -> list[str]:
        urls = set()
        logger.info(f"Fetching sitemap: {sitemap_url}")
        content = await self.fetcher.fetch(sitemap_url)

        if not content:
            return []

        try:
            soup = BeautifulSoup(content, 'xml')

            sitemap_tags = soup.find_all('sitemap')
            if sitemap_tags:
                logger.info(f"Found sitemap index at {sitemap_url} with {len(sitemap_tags)} sitemaps.")
                tasks = []
                for sm in sitemap_tags:
                    loc = sm.find('loc')
                    if loc and loc.text:
                        sub_sitemap_url = loc.text.strip()
                        tasks.append(self.get_urls(sub_sitemap_url, min_lastmod))

                results = await asyncio.gather(*tasks, return_exceptions=True)
                for res in results:
                    if isinstance(res, list):
                        urls.update(res)

            url_tags = soup.find_all('url')
            if url_tags:
                count = 0
                skipped = 0
                for url_tag in url_tags:
                    loc = url_tag.find('loc')
                    if not loc or not loc.text:
                        continue

                    url = loc.text.strip()

                    if min_lastmod is not None:
                        lastmod_tag = url_tag.find('lastmod')
                        if lastmod_tag and lastmod_tag.text:
                            try:
                                from datetime import datetime
                                lm = lastmod_tag.text.strip()
                                for fmt in ('%Y-%m-%d', '%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S'):
                                    try:
                                        ts = datetime.strptime(lm, fmt).timestamp()
                                        self._lastmod_cache[url] = ts
                                        if ts < min_lastmod:
                                            skipped += 1
                                            continue
                                        break
                                    except ValueError:
                                        continue
                            except Exception:
                                pass

                    urls.add(url)
                    count += 1

                if skipped:
                    logger.info(f"Skipped {skipped} unchanged URLs from {sitemap_url}")
                logger.info(f"Extracted {count} URLs from {sitemap_url}")

            return list(urls)

        except Exception as e:
            logger.error(f"Error parsing sitemap {sitemap_url}: {e}")
            return list(urls)
