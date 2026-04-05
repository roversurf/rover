import aiohttp
import asyncio
import logging
from typing import Optional
from .config_manager import ConfigManager

logger = logging.getLogger(__name__)


class AsyncFetcher:
    def __init__(self):
        self.config = ConfigManager()
        self.fetcher_config = self.config._load_yaml("fetcher.config") or {}
        self.timeout_val = self.fetcher_config.get("request_timeout", 10)
        self.timeout = aiohttp.ClientTimeout(total=self.timeout_val)
        self.session: Optional[aiohttp.ClientSession] = None
        
        # Retry configuration
        self.max_retries = self.fetcher_config.get("max_retries", 3)
        self.retry_delay = self.fetcher_config.get("retry_delay", 1.0)
        self.retry_status_codes = {429, 500, 502, 503, 504}
        
        # Stats tracking
        self.stats = {"fetched": 0, "retried": 0, "failed": 0, "timeouts": 0}

    def _get_headers(self):
        headers = self.fetcher_config.get("headers", {}).copy()
        headers["User-Agent"] = self.config.get_random_user_agent()
        return headers

    async def init_session(self):
        if self.session is None or self.session.closed:
            max_conn = self.fetcher_config.get("max_concurrent_connections", 3000)
            connector = aiohttp.TCPConnector(
                limit=max_conn,
                ttl_dns_cache=300,  # Cache DNS for 5 mins
                enable_cleanup_closed=True,
            )
            self.session = aiohttp.ClientSession(connector=connector, timeout=self.timeout)

    async def close_session(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def fetch(self, url: str) -> Optional[str]:
        """Fetch URL with automatic retries on transient failures."""
        if not self.session:
            await self.init_session()
        
        last_error = None
        for attempt in range(self.max_retries):
            try:
                proxy = self.config.get_random_proxy()
                async with self.session.get(url, headers=self._get_headers(), allow_redirects=True, proxy=proxy) as response:
                    if response.status == 200:
                        self.stats["fetched"] += 1
                        return await response.text()
                    elif response.status in self.retry_status_codes:
                        self.stats["retried"] += 1
                        wait = self.retry_delay * (2 ** attempt)  # Exponential backoff
                        if response.status == 429:
                            # Rate limited — respect Retry-After if present
                            retry_after = response.headers.get("Retry-After")
                            if retry_after:
                                try:
                                    wait = min(float(retry_after), 30.0)
                                except ValueError:
                                    pass
                        logger.debug(f"Retry {attempt+1}/{self.max_retries} for {url} (status {response.status}), waiting {wait:.1f}s")
                        await asyncio.sleep(wait)
                        continue
                    elif response.status in {301, 302, 404, 410}:
                        # Permanent errors — don't retry
                        logger.debug(f"Permanent error {response.status} for {url}")
                        self.stats["failed"] += 1
                        return None
                    else:
                        logger.warning(f"Failed to fetch {url}: Status {response.status}")
                        self.stats["failed"] += 1
                        return None
            except asyncio.TimeoutError:
                self.stats["timeouts"] += 1
                last_error = "timeout"
                if attempt < self.max_retries - 1:
                    wait = self.retry_delay * (2 ** attempt)
                    logger.debug(f"Timeout retry {attempt+1}/{self.max_retries} for {url}")
                    await asyncio.sleep(wait)
            except aiohttp.ClientError as e:
                last_error = str(e)
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay)
            except Exception as e:
                last_error = str(e)
                self.stats["failed"] += 1
                return None
        
        if last_error:
            logger.debug(f"All {self.max_retries} retries exhausted for {url}: {last_error}")
        self.stats["failed"] += 1
        return None

    async def fetch_binary(self, url: str) -> Optional[bytes]:
        if not self.session:
            await self.init_session()
        try:
            proxy = self.config.get_random_proxy()
            async with self.session.get(url, headers=self._get_headers(), allow_redirects=True, proxy=proxy) as response:
                if response.status == 200:
                    return await response.read()
                return None
        except Exception:
            return None

    def get_stats(self) -> dict:
        """Return fetcher statistics."""
        return self.stats.copy()
