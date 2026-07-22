import time
import logging
from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse
from .fetcher import AsyncFetcher
from .config_manager import ConfigManager

logger = logging.getLogger(__name__)

ROBOTS_TTL = 86400  # 24 hours


class RobotParser:
    def __init__(self, fetcher: AsyncFetcher):
        self.fetcher = fetcher
        self.config = ConfigManager()
        self._cache: dict[str, tuple[RobotFileParser, float]] = {}

    async def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        parsed = urlparse(url)
        domain = parsed.netloc
        if not domain:
            return False

        if domain in self._cache:
            parser, loaded_at = self._cache[domain]
            if time.time() - loaded_at < ROBOTS_TTL:
                return parser.can_fetch(user_agent, url)
            del self._cache[domain]

        await self._load_robots_txt(domain, parsed.scheme)

        if domain in self._cache:
            return self._cache[domain][0].can_fetch(user_agent, url)
        return True

    async def _load_robots_txt(self, domain: str, scheme: str):
        robots_url = f"{scheme}://{domain}/robots.txt"
        content = await self.fetcher.fetch(robots_url)

        parser = RobotFileParser()
        parser.set_url(robots_url)

        if content:
            lines = content.splitlines()
            parser.parse(lines)
        else:
            pass

        self._cache[domain] = (parser, time.time())
        logger.debug(f"Loaded robots.txt for {domain}")

    def purge_expired(self):
        now = time.time()
        expired = [d for d, (_, t) in self._cache.items() if now - t >= ROBOTS_TTL]
        for d in expired:
            del self._cache[d]
