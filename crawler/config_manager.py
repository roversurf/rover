import yaml
import os
import random
import logging

class ConfigManager:
    def __init__(self, config_dir="crawler/configs"):
        self.config_dir = config_dir
        self.crawler_config = self._load_yaml("crawler.yaml")
        self.seeds = self._load_lines("seeds.txt")
        self.user_agents = self._load_lines("user_agents.txt")
        self.blacklist = self._load_lines("blacklist.txt")
        self.proxies = self._load_lines("proxies.txt")
        
    def _load_yaml(self, filename):
        path = os.path.join(self.config_dir, filename)
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        return {}

    def _load_lines(self, filename):
        path = os.path.join(self.config_dir, filename)
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return [line.strip() for line in f if line.strip() and not line.startswith('#')]
        return []

    def get_random_user_agent(self):
        return random.choice(self.user_agents) if self.user_agents else "Spider/1.0"

    def is_blacklisted(self, url):
        from urllib.parse import urlparse
        domain = urlparse(url).netloc
        for pattern in self.blacklist:
            if pattern in domain:
                return True
        return False

    def get_random_proxy(self):
        return random.choice(self.proxies) if self.proxies else None
