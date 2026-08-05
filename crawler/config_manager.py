import yaml
import os
import random
import logging

logger = logging.getLogger(__name__)


class ConfigManager:
    def __init__(self, config_dir: str = "crawler/configs"):
        self.config_dir = config_dir
        self.crawler_config = self._load_yaml("crawler.yaml")
        self.seeds = self._load_lines("seeds.txt")
        self.user_agents = self._load_lines("user_agents.txt")
        self.blacklist = self._load_lines("blacklist.txt")
        self.proxies = self._load_lines("proxies.txt")

    def _load_yaml(self, filename: str) -> dict:
        path = os.path.join(self.config_dir, filename)
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    return yaml.safe_load(f) or {}
            except Exception as e:
                logger.error(f"Failed to load {path}: {e}")
        return {}

    def _load_lines(self, filename: str) -> list[str]:
        path = os.path.join(self.config_dir, filename)
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return [line.strip() for line in f if line.strip() and not line.startswith('#')]
        return []

    def get(self, *keys, default=None):
        val = self.crawler_config
        for k in keys:
            if isinstance(val, dict):
                val = val.get(k)
            else:
                return default
        return val if val is not None else default

    def get_random_user_agent(self) -> str:
        return random.choice(self.user_agents) if self.user_agents else "RoverBot/2.0"

    def is_blacklisted(self, url: str) -> bool:
        from urllib.parse import urlparse
        domain = urlparse(url).netloc
        for pattern in self.blacklist:
            if pattern in domain:
                return True
        return False

    def get_random_proxy(self) -> str | None:
        return random.choice(self.proxies) if self.proxies else None
