import time
import logging
import threading

logger = logging.getLogger(__name__)


class CrawlMonitor:
    def __init__(self):
        self._lock = threading.Lock()
        self._start_time = time.time()
        self.pages_crawled = 0
        self.pages_failed = 0
        self.pages_skipped = 0
        self.links_discovered = 0
        self.batches_flushed = 0
        self.bytes_fetched = 0
        self.domains_seen: set[str] = set()
        self._last_report = time.time()
        self._report_interval = 60

    def record_crawl(self, domain: str = ""):
        with self._lock:
            self.pages_crawled += 1
            if domain:
                self.domains_seen.add(domain)

    def record_failure(self):
        with self._lock:
            self.pages_failed += 1

    def record_skip(self):
        with self._lock:
            self.pages_skipped += 1

    def record_links(self, count: int):
        with self._lock:
            self.links_discovered += count

    def record_flush(self, count: int):
        with self._lock:
            self.batches_flushed += 1

    def record_bytes(self, size: int):
        with self._lock:
            self.bytes_fetched += size

    def elapsed(self) -> float:
        return time.time() - self._start_time

    def pages_per_second(self) -> float:
        e = self.elapsed()
        return self.pages_crawled / e if e > 0 else 0

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "elapsed_s": round(self.elapsed(), 1),
                "pages_crawled": self.pages_crawled,
                "pages_failed": self.pages_failed,
                "pages_skipped": self.pages_skipped,
                "links_discovered": self.links_discovered,
                "batches_flushed": self.batches_flushed,
                "domains_seen": len(self.domains_seen),
                "pages_per_second": round(self.pages_per_second(), 2),
                "mb_fetched": round(self.bytes_fetched / (1024 * 1024), 1),
            }

    def maybe_report(self):
        now = time.time()
        if now - self._last_report >= self._report_interval:
            self._last_report = now
            s = self.snapshot()
            logger.info(
                f"[MONITOR] crawled={s['pages_crawled']} failed={s['pages_failed']} "
                f"skipped={s['pages_skipped']} links={s['links_discovered']} "
                f"domains={s['domains_seen']} rate={s['pages_per_second']}/s "
                f"elapsed={s['elapsed_s']}s fetched={s['mb_fetched']}MB"
            )

    def reset(self):
        with self._lock:
            self._start_time = time.time()
            self.pages_crawled = 0
            self.pages_failed = 0
            self.pages_skipped = 0
            self.links_discovered = 0
            self.batches_flushed = 0
            self.bytes_fetched = 0
            self.domains_seen.clear()
