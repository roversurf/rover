import aiohttp
import asyncio
import logging
from typing import Optional
from .config_manager import ConfigManager

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    'text/html', 'text/plain', 'application/xhtml+xml',
    'application/xml', 'text/xml',
}

MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB


class AsyncFetcher:
    def __init__(self):
        self.config = ConfigManager()
        self.fetcher_config = self.config._load_yaml("fetcher.config") or {}
        self.timeout_val = self.fetcher_config.get("request_timeout", 15)
        self.timeout = aiohttp.ClientTimeout(total=self.timeout_val, connect=5)
        self.session: Optional[aiohttp.ClientSession] = None

        self.max_retries = self.fetcher_config.get("max_retries", 3)
        self.retry_delay = self.fetcher_config.get("retry_delay", 1.0)
        self.retry_status_codes = {429, 500, 502, 503, 504}

        self.stats = {
            "fetched": 0, "retried": 0, "failed": 0,
            "timeouts": 0, "skipped_content_type": 0,
            "skipped_too_large": 0,
        }

    def _get_headers(self) -> dict:
        headers = self.fetcher_config.get("headers", {}).copy()
        headers["User-Agent"] = self.config.get_random_user_agent()
        headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
        headers["Accept-Language"] = "en-US,en;q=0.9,tr;q=0.8"
        headers["Accept-Encoding"] = "gzip, deflate, br"
        return headers

    async def init_session(self):
        if self.session is None or self.session.closed:
            max_conn = self.fetcher_config.get("max_concurrent_connections", 3000)
            connector = aiohttp.TCPConnector(
                limit=max_conn,
                ttl_dns_cache=300,
                enable_cleanup_closed=True,
                force_close=False,
            )
            self.session = aiohttp.ClientSession(connector=connector, timeout=self.timeout)

    async def close_session(self):
        if self.session and not self.session.closed:
            await self.session.close()

    def _detect_encoding(self, response: aiohttp.ClientResponse, raw_bytes: bytes) -> str:
        ct = response.headers.get('Content-Type', '')
        if 'charset=' in ct:
            enc = ct.split('charset=')[-1].strip().split(';')[0]
            if enc:
                return enc

        if raw_bytes[:3] == b'\xef\xbb\xbf':
            return 'utf-8-sig'
        if raw_bytes[:2] in (b'\xff\xfe', b'\xfe\xff'):
            return 'utf-16'

        head = raw_bytes[:4096]
        for marker in [b'charset=', b'charset=']:
            idx = head.find(marker)
            if idx != -1:
                snippet = head[idx + len(marker):idx + len(marker) + 20]
                for enc in ['utf-8', 'iso-8859-1', 'windows-1252', 'iso-8859-9', 'shift_jis', 'gb2312', 'euc-kr']:
                    if enc.encode() in snippet.lower():
                        return enc

        return 'utf-8'

    def _is_valid_content_type(self, content_type: str) -> bool:
        if not content_type:
            return True
        ct = content_type.split(';')[0].strip().lower()
        for allowed in ALLOWED_CONTENT_TYPES:
            if ct == allowed or ct.startswith(allowed):
                return True
        return False

    async def head_check(self, url: str) -> tuple[bool, str | None, int | None]:
        if not self.session:
            await self.init_session()
        try:
            proxy = self.config.get_random_proxy()
            async with self.session.head(
                url, headers=self._get_headers(),
                allow_redirects=True, proxy=proxy, timeout=aiohttp.ClientTimeout(total=8)
            ) as resp:
                if resp.status != 200:
                    return False, None, resp.status
                ct = resp.headers.get('Content-Type', '')
                cl = resp.headers.get('Content-Length')
                length = int(cl) if cl and cl.isdigit() else None
                if not self._is_valid_content_type(ct):
                    self.stats["skipped_content_type"] += 1
                    return False, None, resp.status
                if length and length > MAX_CONTENT_LENGTH:
                    self.stats["skipped_too_large"] += 1
                    return False, None, resp.status
                return True, ct, resp.status
        except Exception:
            return True, None, None

    async def fetch(self, url: str) -> Optional[str]:
        if not self.session:
            await self.init_session()

        last_error = None
        for attempt in range(self.max_retries):
            try:
                proxy = self.config.get_random_proxy()
                async with self.session.get(
                    url, headers=self._get_headers(),
                    allow_redirects=True, proxy=proxy
                ) as response:
                    if response.status == 200:
                        content_type = response.headers.get('Content-Type', '')
                        if not self._is_valid_content_type(content_type):
                            self.stats["skipped_content_type"] += 1
                            return None

                        raw = await response.read()
                        if len(raw) > MAX_CONTENT_LENGTH:
                            self.stats["skipped_too_large"] += 1
                            return None

                        encoding = self._detect_encoding(response, raw)
                        try:
                            return raw.decode(encoding, errors='replace')
                        except (LookupError, UnicodeDecodeError):
                            return raw.decode('utf-8', errors='replace')

                    elif response.status in self.retry_status_codes:
                        self.stats["retried"] += 1
                        wait = self.retry_delay * (2 ** attempt)
                        if response.status == 429:
                            retry_after = response.headers.get("Retry-After")
                            if retry_after:
                                try:
                                    wait = min(float(retry_after), 30.0)
                                except ValueError:
                                    pass
                        await asyncio.sleep(wait)
                        continue
                    elif response.status in {301, 302, 404, 410}:
                        self.stats["failed"] += 1
                        return None
                    else:
                        self.stats["failed"] += 1
                        return None
            except asyncio.TimeoutError:
                self.stats["timeouts"] += 1
                last_error = "timeout"
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (2 ** attempt))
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
        return self.stats.copy()
