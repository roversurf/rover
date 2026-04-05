from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse, urljoin
from .fetcher import AsyncFetcher
import logging

logger = logging.getLogger(__name__)

from .config_manager import ConfigManager

class RobotParser:
    def __init__(self, fetcher: AsyncFetcher):
        self.fetcher = fetcher
        self.config = ConfigManager()
        self.parsers = {}  # Cache: domain -> RobotFileParser

    async def can_fetch(self, url: str, user_agent: str = "*") -> bool:
        parsed = urlparse(url)
        domain = parsed.netloc
        if not domain:
            return False

        if domain not in self.parsers:
            await self._load_robots_txt(domain, parsed.scheme)

        parser = self.parsers.get(domain)
        if parser:
            return parser.can_fetch(user_agent, url)
        return True  # If no robots.txt or failed to load, assume allowed (standard behavior varies, but we'll be permissive or restrictive based on policy. Let's be permissive but polite)

    async def _load_robots_txt(self, domain: str, scheme: str):
        robots_url = f"{scheme}://{domain}/robots.txt"
        content = await self.fetcher.fetch(robots_url)
        
        parser = RobotFileParser()
        parser.set_url(robots_url)
        
        if content:
            lines = content.splitlines()
            parser.parse(lines)
        else:
            # If we can't fetch robots.txt, we might assume it doesn't exist (allow all)
            # or strictly disallow. Standard is often allow all if 404.
            # We'll treat empty content as "allow all".
            pass
            
        self.parsers[domain] = parser
        logger.info(f"Loaded robots.txt for {domain}")
