"""
Persistent URL Frontier backed by SQLite.
Provides: depth tracking, per-domain page counting, content dedup, LRU eviction.
"""
import sqlite3
import os
import time
import logging
import threading
from urllib.parse import urlparse
from collections import OrderedDict

logger = logging.getLogger(__name__)

_DOMAIN_TLDS = {
    'co.uk', 'co.jp', 'co.kr', 'co.nz', 'com.au', 'com.br', 'com.cn',
    'com.mx', 'com.tr', 'com.tw', 'co.in', 'org.uk', 'net.au',
}


def _extract_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    if netloc.startswith('www.'):
        netloc = netloc[4:]
    parts = netloc.split('.')
    if len(parts) >= 3:
        tail = '.'.join(parts[-2:])
        if tail in _DOMAIN_TLDS:
            return '.'.join(parts[-3:])
    return netloc


class URLFrontier:
    def __init__(self, db_path: str = "data/url_frontier.db", max_seen: int = 5_000_000):
        self.db_path = db_path
        self.max_seen = max_seen
        self._local = threading.local()
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path, timeout=10)
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn.execute("PRAGMA cache_size=-64000")
        return self._local.conn

    def _init_db(self):
        db_dir = os.path.dirname(self.db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = self._get_conn()
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS seen_urls (
                url TEXT PRIMARY KEY,
                domain TEXT NOT NULL,
                depth INTEGER NOT NULL DEFAULT 0,
                content_hash TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at REAL NOT NULL,
                last_accessed REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_status ON seen_urls(status);
            CREATE INDEX IF NOT EXISTS idx_domain ON seen_urls(domain);
            CREATE INDEX IF NOT EXISTS idx_domain_status ON seen_urls(domain, status);

            CREATE TABLE IF NOT EXISTS domain_stats (
                domain TEXT PRIMARY KEY,
                page_count INTEGER NOT NULL DEFAULT 0,
                last_crawl_at REAL
            );

            CREATE TABLE IF NOT EXISTS crawl_state (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)
        conn.commit()

    def is_seen(self, url: str) -> bool:
        conn = self._get_conn()
        row = conn.execute("SELECT 1 FROM seen_urls WHERE url = ?", (url,)).fetchone()
        return row is not None

    def mark_seen(self, url: str, depth: int = 0, content_hash: str | None = None) -> bool:
        conn = self._get_conn()
        if self.is_seen(url):
            return False
        domain = _extract_domain(url)
        now = time.time()
        try:
            conn.execute(
                "INSERT INTO seen_urls (url, domain, depth, content_hash, status, created_at, last_accessed) "
                "VALUES (?, ?, ?, ?, 'pending', ?, ?)",
                (url, domain, depth, content_hash, now, now)
            )
            conn.execute(
                "INSERT INTO domain_stats (domain, page_count, last_crawl_at) "
                "VALUES (?, 1, ?) ON CONFLICT(domain) DO UPDATE SET page_count = page_count + 1, last_crawl_at = ?",
                (domain, now, now)
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def mark_crawled(self, url: str):
        conn = self._get_conn()
        now = time.time()
        conn.execute(
            "UPDATE seen_urls SET status = 'crawled', last_accessed = ? WHERE url = ?",
            (now, url)
        )
        conn.commit()

    def update_content_hash(self, url: str, content_hash: str):
        conn = self._get_conn()
        conn.execute(
            "UPDATE seen_urls SET content_hash = ? WHERE url = ? AND content_hash IS NULL",
            (content_hash, url)
        )
        conn.commit()

    def mark_failed(self, url: str):
        conn = self._get_conn()
        conn.execute(
            "UPDATE seen_urls SET status = 'failed', last_accessed = ? WHERE url = ?",
            (time.time(), url)
        )
        conn.commit()

    def get_depth(self, url: str) -> int:
        conn = self._get_conn()
        row = conn.execute("SELECT depth FROM seen_urls WHERE url = ?", (url,)).fetchone()
        return row[0] if row else -1

    def domain_page_count(self, domain: str) -> int:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT page_count FROM domain_stats WHERE domain = ?", (domain,)
        ).fetchone()
        return row[0] if row else 0

    def has_content_hash(self, content_hash: str) -> bool:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT 1 FROM seen_urls WHERE content_hash = ? AND content_hash IS NOT NULL LIMIT 1",
            (content_hash,)
        ).fetchone()
        return row is not None

    def save_state(self, key: str, value: str):
        conn = self._get_conn()
        conn.execute(
            "INSERT INTO crawl_state (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = ?",
            (key, value, value)
        )
        conn.commit()

    def load_state(self, key: str) -> str | None:
        conn = self._get_conn()
        row = conn.execute("SELECT value FROM crawl_state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def evict_old(self, keep_count: int | None = None):
        keep = keep_count or self.max_seen
        conn = self._get_conn()
        total = conn.execute("SELECT COUNT(*) FROM seen_urls").fetchone()[0]
        if total <= keep:
            return 0
        to_delete = total - keep
        conn.execute(
            "DELETE FROM seen_urls WHERE url IN "
            "(SELECT url FROM seen_urls ORDER BY last_accessed ASC LIMIT ?)",
            (to_delete,)
        )
        conn.commit()
        logger.info(f"Evicted {to_delete} old URLs from frontier")
        return to_delete

    def stats(self) -> dict:
        conn = self._get_conn()
        total = conn.execute("SELECT COUNT(*) FROM seen_urls").fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM seen_urls WHERE status = 'pending'").fetchone()[0]
        crawled = conn.execute("SELECT COUNT(*) FROM seen_urls WHERE status = 'crawled'").fetchone()[0]
        failed = conn.execute("SELECT COUNT(*) FROM seen_urls WHERE status = 'failed'").fetchone()[0]
        domains = conn.execute("SELECT COUNT(*) FROM domain_stats").fetchone()[0]
        return {
            "total_urls": total,
            "pending": pending,
            "crawled": crawled,
            "failed": failed,
            "domains": domains,
        }
