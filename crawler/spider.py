import asyncio
import hashlib
import logging
import re
import time
from datetime import datetime
from .fetcher import AsyncFetcher
from .robot_parser import RobotParser
from .sitemap_parser import SitemapParser
from .frontier import URLFrontier, _extract_domain
from .monitor import CrawlMonitor
from indexer.db_indexer import DBIndexer
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

from .config_manager import ConfigManager

logger = logging.getLogger(__name__)

TRANSPARENT_FORMATS = {"png", "webp", "gif", "svg", "avif"}

FORMAT_MAP = {
    "jpg": "jpg", "jpeg": "jpg",
    "png": "png", "gif": "gif",
    "webp": "webp", "svg": "svg",
    "ico": "ico", "bmp": "bmp",
    "avif": "avif", "tiff": "tiff", "tif": "tiff",
}

YOUTUBE_RE = re.compile(r'(?:youtube\.com/embed/|youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})')
VIMEO_RE = re.compile(r'(?:player\.)?vimeo\.com/(?:video/)?(\d+)')


def _get_image_format(url: str) -> str:
    """Extract image format from URL."""
    try:
        path = urlparse(url).path.lower().split("?")[0]
        ext = path.rsplit(".", 1)[-1] if "." in path else ""
        return FORMAT_MAP.get(ext, "unknown")
    except Exception:
        return "unknown"


def _parse_duration(val: str) -> str:
    """Parse various duration formats (ISO 8601, MM:SS, seconds) to raw seconds."""
    if not val:
        return ""
    val = str(val).strip().upper()
    
    iso_match = re.match(r'^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$', val)
    if iso_match:
        h = int(iso_match.group(1) or 0)
        m = int(iso_match.group(2) or 0)
        s = int(iso_match.group(3) or 0)
        return str(h * 3600 + m * 60 + s)
    
    time_match = re.match(r'^(?:(?:(\d+):)?(\d+):)?(\d+)$', val)
    if time_match:
        h = int(time_match.group(1) or 0)
        m = int(time_match.group(2) or 0)
        s = int(time_match.group(3) or 0)
        return str(h * 3600 + m * 60 + s)
        
    numeric_match = re.search(r'^(\d+)(?:\.\d+)?$', val)
    if numeric_match:
        return numeric_match.group(1)
        
    return ""

def _parse_dimension(val) -> int | None:
    """Parse a width/height attribute to integer."""
    if val is None:
        return None
    try:
        # Handle "100px", "100%", "100"
        cleaned = str(val).strip().rstrip("px").rstrip("%").strip()
        if "%" in str(val):
            return None  # percentage dimensions are useless
        num = int(float(cleaned))
        return num if 1 <= num <= 20000 else None
    except (ValueError, TypeError):
        return None



class Spider:
    def __init__(self, start_urls: list[str], max_concurrent: int | None = None, max_pages: int | None = None):
        self.config = ConfigManager()
        crawler_cfg = self.config.crawler_config.get('crawler', {})

        self.start_urls = start_urls

        concurrency_cfg = crawler_cfg.get('concurrency', 20)
        if max_concurrent is not None:
            self.max_concurrent = max_concurrent
        elif concurrency_cfg == "DYNAMIC":
            import os, resource, subprocess
            cpu = os.cpu_count() or 4
            fd_limit = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
            try:
                mem_bytes = int(subprocess.check_output(['sysctl', '-n', 'hw.physmem'], stderr=subprocess.DEVNULL).strip())
            except Exception:
                try:
                    with open('/proc/meminfo') as f:
                        mem_bytes = int(f.readline().split()[1]) * 1024
                except Exception:
                    mem_bytes = 8 * 1024**3
            mem_gb = mem_bytes / (1024**3)
            ram_workers = int((mem_gb * 0.5 * 1024) / 5)
            fd_workers = fd_limit // 4
            self.max_concurrent = min(ram_workers, fd_workers)
            logger.info(f"DYNAMIC concurrency: RAM={mem_gb:.1f}GB -> {ram_workers}, FD={fd_limit} -> {fd_workers}, result={self.max_concurrent}")
        else:
            self.max_concurrent = concurrency_cfg

        max_pages_cfg = crawler_cfg.get('total_max_pages', None)
        if max_pages is not None:
            self.max_pages = max_pages
        elif max_pages_cfg == "MAX" or max_pages_cfg is None:
            self.max_pages = None
        else:
            self.max_pages = max_pages_cfg

        self.max_depth = crawler_cfg.get('max_depth', 6)
        self.max_pages_per_domain = crawler_cfg.get('max_pages_per_domain', 1000)
        self.per_domain_delay = crawler_cfg.get('per_domain_delay', 0.3)
        self.batch_size = crawler_cfg.get('batch_size', 50)
        self.head_check_enabled = crawler_cfg.get('head_check', True)
        self.dedup_content = crawler_cfg.get('dedup_content', True)
        self.canonical_enabled = crawler_cfg.get('canonical_urls', True)

        self.fetcher = AsyncFetcher()
        self.robot_parser = RobotParser(self.fetcher)
        self.sitemap_parser = SitemapParser(self.fetcher)
        self.indexer = DBIndexer()
        self.frontier = URLFrontier(db_path=crawler_cfg.get('storage', {}).get('frontier_db', 'data/url_frontier.db'))
        self.monitor = CrawlMonitor()

        self.queue = asyncio.Queue()
        self.crawled_count = 0
        self.allowed_domains = None

        self._batch_buffer = []
        self._batch_lock = asyncio.Lock()
        self._index_queue = asyncio.Queue()
        self._flush_tasks = set()
        self._indexer_workers = []
        self.indexer_concurrency = min(max(self.max_concurrent // 5, 5), 150)

        self._domain_last_access: dict[str, float] = {}
        self._domain_lock = asyncio.Lock()

    async def run(self):
        logger.info(f"Starting Spider crawl on: {len(self.start_urls)} seeds, concurrency={self.max_concurrent}")
        await self.fetcher.init_session()

        self._indexer_workers = [asyncio.create_task(self._background_indexer()) for _ in range(self.indexer_concurrency)]
        logger.info(f"Background indexer: {self.indexer_concurrency} workers")

        workers = [asyncio.create_task(self._worker()) for _ in range(self.max_concurrent)]

        feeder = asyncio.create_task(self._feed_seeds())

        await feeder
        await self.queue.join()

        await self._flush_batch(wait=True)

        if self._flush_tasks:
            await asyncio.gather(*self._flush_tasks, return_exceptions=True)

        for _ in range(self.indexer_concurrency):
            await self._index_queue.put(None)
        await asyncio.gather(*self._indexer_workers, return_exceptions=True)

        for w in workers:
            w.cancel()

        await self.fetcher.close_session()
        self.frontier.evict_old()
        self.monitor.maybe_report()
        stats = self.monitor.snapshot()
        frontier_stats = self.frontier.stats()
        logger.info(f"Crawl finished. {stats['pages_crawled']} crawled, {stats['pages_failed']} failed, "
                     f"{stats['pages_skipped']} skipped, {stats['links_discovered']} links, "
                     f"{stats['domains_seen']} domains. Frontier: {frontier_stats}")

    async def _feed_seeds(self):
        sitemaps = []
        direct_urls = []

        for url in self.start_urls:
            if "sitemap" in url.lower() and (url.endswith(".xml") or url.endswith(".xml.gz")):
                sitemaps.append(url)
            elif not self.frontier.is_seen(url):
                direct_urls.append(url)

        for url in direct_urls:
            self.frontier.mark_seen(url, depth=0)
            await self.queue.put(url)
        logger.info(f"Queued {len(direct_urls)} direct URLs")

        if sitemaps:
            batch_size = 1000
            total_sitemap_urls = 0
            for i in range(0, len(sitemaps), batch_size):
                batch = sitemaps[i:i + batch_size]
                tasks = [self.sitemap_parser.get_urls(sm_url) for sm_url in batch]
                results = await asyncio.gather(*tasks, return_exceptions=True)

                for result in results:
                    if isinstance(result, list):
                        for s_url in result:
                            if not self.frontier.is_seen(s_url):
                                self.frontier.mark_seen(s_url, depth=0)
                                await self.queue.put(s_url)
                                total_sitemap_urls += 1

                logger.info(f"Sitemaps batch {i // batch_size + 1}: {len(batch)} parsed, {total_sitemap_urls} URLs queued")

            logger.info(f"All {len(sitemaps)} sitemaps done. {total_sitemap_urls} URLs queued.")
            
    async def _worker(self):
        while True:
            url = None
            try:
                url = await self.queue.get()
                if url:
                    if not self.config.is_blacklisted(url):
                        domain = _extract_domain(url)
                        async with self._domain_lock:
                            last = self._domain_last_access.get(domain, 0)
                            now = time.time()
                            wait = self.per_domain_delay - (now - last)
                            if wait > 0:
                                await asyncio.sleep(wait)
                            self._domain_last_access[domain] = time.time()
                        await self.process_url(url)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker error: {e}")
            finally:
                if url:
                    self.queue.task_done()

    async def _flush_batch(self, wait=False):
        """Flush buffered pages to DB and ES. Fire-and-forget unless wait=True."""
        async with self._batch_lock:
            if not self._batch_buffer:
                return
            batch = self._batch_buffer[:]
            self._batch_buffer.clear()

        if wait:
            await self._do_flush(batch)
        else:
            task = asyncio.create_task(self._do_flush(batch))
            self._flush_tasks.add(task)
            task.add_done_callback(self._flush_tasks.discard)

    async def _do_flush(self, batch):
        """Actual flush: pages + images + videos to DB, bulk to ES, queue inverted index."""
        logger.info(f"Flushing {len(batch)} pages to DB + ES...")

        try:
            from lib.db import get_db_connection
            async with get_db_connection() as conn:
                for item in batch:
                    try:
                        page_id = await conn.fetchval("""
                            INSERT INTO pages (url, title, description, content, content_hash, http_status, crawled_at, price, favicon_url)
                            VALUES ($1, $2, $3, $4, $5, $6, NOW(), $7, $8)
                            ON CONFLICT (url) DO UPDATE 
                            SET title = EXCLUDED.title, 
                                description = EXCLUDED.description,
                                content = EXCLUDED.content,
                                crawled_at = NOW(),
                                http_status = EXCLUDED.http_status,
                                price = COALESCE(EXCLUDED.price, pages.price),
                                favicon_url = COALESCE(EXCLUDED.favicon_url, pages.favicon_url)
                            RETURNING id
                        """, item["url"], item["title"], item["description"], item["content"], item["content_hash"], 200, item.get("price"), item.get("favicon_url"))
                        item["page_id"] = page_id
                    except Exception as e:
                        logger.error(f"DB insert error for {item['url']}: {e}")
                        item["page_id"] = None

                for item in batch:
                    if item.get("page_id") and item.get("content_hash"):
                        self.frontier.update_content_hash(item["url"], item["content_hash"])

                for item in batch:
                    if item.get("page_id") and item.get("images"):
                        for img in item["images"]:
                            try:
                                await conn.execute("""
                                    INSERT INTO images (page_id, url, alt, width, height, format, has_transparency, is_grayscale)
                                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                                    ON CONFLICT (url) DO UPDATE SET
                                        alt = COALESCE(NULLIF(EXCLUDED.alt, ''), images.alt),
                                        width = COALESCE(EXCLUDED.width, images.width),
                                        height = COALESCE(EXCLUDED.height, images.height),
                                        format = COALESCE(NULLIF(EXCLUDED.format, 'unknown'), images.format),
                                        has_transparency = EXCLUDED.has_transparency,
                                        is_grayscale = EXCLUDED.is_grayscale
                                """, item["page_id"], img["url"], img["alt"], img.get("width"), img.get("height"), img["format"], img["has_transparency"], img["is_grayscale"])
                            except Exception:
                                pass

                for item in batch:
                    if item.get("page_id") and item.get("videos"):
                        for vid in item["videos"]:
                            try:
                                await conn.execute("""
                                    INSERT INTO videos (page_id, url, title, thumbnail_url, duration)
                                    VALUES ($1, $2, $3, $4, $5)
                                    ON CONFLICT (url) DO UPDATE SET
                                        title = COALESCE(NULLIF(EXCLUDED.title, ''), videos.title),
                                        thumbnail_url = COALESCE(NULLIF(EXCLUDED.thumbnail_url, ''), videos.thumbnail_url)
                                """, item["page_id"], vid["url"], vid.get("title", ""), vid.get("thumbnail"), vid.get("duration", ""))
                            except Exception:
                                pass

        except Exception as e:
            logger.error(f"Batch DB flush error: {e}")

        # ── 4. Bulk ES index (idempotent — skip docs already in ES) ──
        try:
            from lib.search_engine import bulk_index_pages, get_es_client, INDEX_NAME
            es = get_es_client()
            es_docs = []
            for item in batch:
                if not item.get("page_id"):
                    continue
                # Check if already indexed in ES
                try:
                    exists = await es.exists(index=INDEX_NAME, id=str(item["page_id"]))
                    if exists:
                        continue
                except Exception:
                    pass  # If check fails, index anyway
                es_docs.append({
                    "page_id": item["page_id"],
                    "url": item["url"],
                    "title": item["title"],
                    "description": item["description"],
                    "content": item["content"],
                    "crawled_at": datetime.now(),
                    "http_status": 200,
                    "price": item.get("price"),
                    "favicon_url": item.get("favicon_url"),
                })
            if es_docs:
                await bulk_index_pages(es_docs)
        except Exception as e:
            logger.error(f"Batch ES flush error: {e}")

        # ── 5. Queue items for background inverted index (non-blocking) ──
        for item in batch:
            if item.get("page_id"):
                await self._index_queue.put(item)

        logger.info(f"Flush done. {len([i for i in batch if i.get('page_id')])} pages written. Index queue: ~{self._index_queue.qsize()}")

    async def _background_indexer(self):
        """Background task: processes inverted index independently from crawling."""
        logger.info("Background indexer started.")
        while True:
            item = await self._index_queue.get()
            if item is None:  # sentinel to stop
                break
            try:
                from lib.db import get_db_connection
                async with get_db_connection() as conn:
                    await self.indexer.index_page(
                        conn, item["page_id"], item["url"], item["title"],
                        item["description"], item["content"],
                        datetime.now(), item.get("price")
                    )
            except Exception as e:
                logger.error(f"Background indexer error for {item['url']}: {e}")
        logger.info("Background indexer stopped.")

    async def process_url(self, url: str):
        if self.max_pages is not None and self.crawled_count >= self.max_pages:
            return

        domain = urlparse(url).netloc
        if not domain or self.config.is_blacklisted(url):
            return

        domain_key = _extract_domain(url)
        depth = self.frontier.get_depth(url)
        if depth < 0:
            depth = 0

        if depth > self.max_depth:
            self.monitor.record_skip()
            return

        if self.frontier.domain_page_count(domain_key) >= self.max_pages_per_domain:
            self.monitor.record_skip()
            return

        if not await self.robot_parser.can_fetch(url):
            logger.info(f"Blocked by robots.txt: {url}")
            self.monitor.record_skip()
            return

        if self.head_check_enabled:
            ok, ct, status = await self.fetcher.head_check(url)
            if not ok:
                self.monitor.record_skip()
                return

        content = await self.fetcher.fetch(url)

        if content:
            content_hash = hashlib.md5(content.encode('utf-8', errors='replace')).hexdigest()

            if self.dedup_content and self.frontier.has_content_hash(content_hash):
                logger.debug(f"Duplicate content skipped: {url}")
                self.frontier.mark_seen(url, depth=depth, content_hash=content_hash)
                self.monitor.record_skip()
                return

            self.crawled_count += 1
            self.frontier.mark_crawled(url)
            self.monitor.record_crawl(domain_key)
            self.monitor.maybe_report()

            if self.crawled_count % 100 == 0:
                try:
                    from lib.db import get_db_connection as _get_conn
                    async with _get_conn() as c:
                        total_pages = await c.fetchval("SELECT COUNT(*) FROM pages")
                    logger.info(f"Crawled {self.crawled_count} URLs this session | Total indexed: {total_pages} pages")
                except Exception:
                    logger.info(f"Crawled {self.crawled_count} pages so far...")

            soup = BeautifulSoup(content, 'lxml')

            canonical_url = None
            if self.canonical_enabled:
                canonical_tag = soup.find('link', rel='canonical')
                if canonical_tag and canonical_tag.get('href'):
                    canonical_href = canonical_tag['href']
                    if canonical_href.startswith('http'):
                        canonical_url = canonical_href
                    elif canonical_href.startswith('/'):
                        p = urlparse(url)
                        canonical_url = f"{p.scheme}://{p.netloc}{canonical_href}"

            title = ""
            if soup.title and soup.title.string:
                title = soup.title.string.strip()

            meta_desc = ""
            og_desc_tag = soup.find('meta', property='og:description')
            if og_desc_tag and og_desc_tag.get('content'):
                meta_desc = og_desc_tag['content'].strip()
            if not meta_desc:
                meta_tag = soup.find('meta', attrs={'name': 'description'})
                if meta_tag and meta_tag.get('content'):
                    meta_desc = meta_tag['content'].strip()

            for el in soup(['script', 'style', 'nav', 'header', 'footer', 'aside', 'iframe', 'noscript', 'svg', 'form', 'button', 'input', 'select', 'textarea']):
                el.decompose()

            for el in soup.find_all(['div', 'section', 'ul', 'ol']):
                text_len = len(el.get_text(strip=True))
                if text_len == 0:
                    continue

                link_text = "".join([a.get_text(strip=True) for a in el.find_all('a')])
                link_density = len(link_text) / text_len

                if link_density > 0.5 and len(el.find_all('a')) > 2:
                    el.decompose()
                    continue

                boilerplate_ids_classes = re.compile(
                    r'(menu|nav|sidebar|footer|header|topbar|breadcrumb|pagination|share|social|advert|promo|cookie|popup|modal|banner|widget|comment|related|popular|trending|newsletter|login|signup|auth|register|search|toolbar|meta|stats|tags|categories|legal|privacy|terms)',
                    re.I
                )
                cls = " ".join(el.get("class", [])) if el.get("class") else ""
                idx = str(el.get("id", ""))

                if boilerplate_ids_classes.search(cls) or boilerplate_ids_classes.search(idx):
                    if not re.search(r'(article|post|content|body|main|text)', f"{cls} {idx}", re.I):
                        el.decompose()

            content_parts = []
            text_content = ""

            priority_tags = ['p', 'h2', 'h1', 'h3', 'h4', 'h5', 'h6', 'a']
            for tag_name in priority_tags:
                tags = soup.find_all(tag_name)
                for tag in tags:
                    txt = tag.get_text(" ", strip=True)
                    if len(txt) > 10:
                        content_parts.append(txt)

                tmp_text = " ".join(content_parts)
                if len(tmp_text.split()) >= 12:
                    text_content = tmp_text
                    break

            if not text_content:
                if content_parts:
                    text_content = " ".join(content_parts)
                else:
                    text_content = soup.get_text(" ", strip=True)

            text_content = re.sub(r'\s+', ' ', text_content)
            text_content = re.sub(r'\s+([,.;:|!?])', r'\1', text_content)
            text_content = re.sub(r'([,.!?;:|])\1+', r'\1', text_content)
            text_content = re.sub(r'[^\x20-\x7E\sğüşıöçĞÜŞİÖÇİı\xC0-\xFF]', '', text_content)
            text_content = text_content.strip()

            description = meta_desc[:500] if meta_desc else text_content[:500]

            price = None
            is_shopping_site = any(shop_domain in domain for shop_domain in ["amazon", "ebay", "etsy", "aliexpress", "temu", "walmart", "target", "bestbuy", "shopify", "hepsiburada", "trendyol", "n11", "mediamarkt", "teknosa", "gittigidiyor"])

            if is_shopping_site:
                price = self._extract_price(soup, text_content)
                if price is None:
                    logger.info(f"Skipping shopping page without price: {url}")
                    return

            favicon_url = self._extract_favicon(soup, url)

            images = self._extract_images_data(soup, url)
            videos = self._extract_videos_data(soup, url)

            page_data = {
                "url": canonical_url or url,
                "title": title,
                "description": description,
                "content": text_content,
                "content_hash": content_hash,
                "price": price,
                "favicon_url": favicon_url,
                "images": images,
                "videos": videos,
            }

            async with self._batch_lock:
                self._batch_buffer.append(page_data)
                should_flush = len(self._batch_buffer) >= self.batch_size

            if should_flush:
                await self._flush_batch()

            current_depth = depth
            links_found = 0
            for a_tag in soup.find_all('a', href=True):
                href = a_tag['href']
                full_url = urljoin(url, href)
                parsed_url = urlparse(full_url)
                clean_url = parsed_url._replace(fragment="").geturl()

                if not self.frontier.is_seen(clean_url):
                    if not self.config.is_blacklisted(clean_url):
                        self.frontier.mark_seen(clean_url, depth=current_depth + 1)
                        await self.queue.put(clean_url)
                        links_found += 1

            self.monitor.record_links(links_found)

            if canonical_url and canonical_url != url and not self.frontier.is_seen(canonical_url):
                self.frontier.mark_seen(canonical_url, depth=depth)
                await self.queue.put(canonical_url)

        else:
            self.frontier.mark_failed(url)
            self.monitor.record_failure()

    def _extract_favicon(self, soup, page_url: str) -> str | None:
        """Extract favicon URL from page HTML. Checks link tags, falls back to /favicon.ico."""
        # Priority order: icon, shortcut icon, apple-touch-icon
        for rel in ['icon', 'shortcut icon', 'apple-touch-icon']:
            link = soup.find('link', rel=lambda r: r and rel in (r if isinstance(r, list) else [r]))
            if link and link.get('href'):
                href = link['href']
                if href.startswith('//'):
                    href = 'https:' + href
                elif href.startswith('/'):
                    parsed = urlparse(page_url)
                    href = f"{parsed.scheme}://{parsed.netloc}{href}"
                elif not href.startswith('http'):
                    href = urljoin(page_url, href)
                return href
        
        # Fallback: domain/favicon.ico
        parsed = urlparse(page_url)
        return f"{parsed.scheme}://{parsed.netloc}/favicon.ico"

    def _extract_price(self, soup, text_content: str) -> float | None:
        """Extract price from shopping page using multiple strategies."""
        # Approximate currency conversion rates to USD (static for performance)
        CURRENCY_TO_USD = {
            'TL': 0.031,  # Turkish Lira
            '₺': 0.031,
            'EUR': 1.08,  # Euro
            '€': 1.08,
            'GBP': 1.27,  # British Pound
            '£': 1.27,
            'USD': 1.0,
            '$': 1.0,
            '¥': 0.0067,  # Japanese Yen
        }
        
        extracted_price = None
        currency = 'USD'
        
        # Strategy 1: Schema.org structured data
        for script in soup.find_all('script', type='application/ld+json'):
            try:
                import json
                data = json.loads(script.string)
                if isinstance(data, dict):
                    # Product schema
                    if data.get('@type') == 'Product' and 'offers' in data:
                        offers = data['offers']
                        if isinstance(offers, dict) and 'price' in offers:
                            price = float(str(offers['price']).replace(',', '.'))
                            curr = offers.get('priceCurrency', 'USD')
                            if 0.01 <= price <= 1000000:
                                rate = CURRENCY_TO_USD.get(curr, 1.0)
                                return price * rate
                        elif isinstance(offers, list) and len(offers) > 0 and 'price' in offers[0]:
                            price = float(str(offers[0]['price']).replace(',', '.'))
                            curr = offers[0].get('priceCurrency', 'USD')
                            if 0.01 <= price <= 1000000:
                                rate = CURRENCY_TO_USD.get(curr, 1.0)
                                return price * rate
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and item.get('@type') == 'Product' and 'offers' in item:
                            offers = item['offers']
                            if isinstance(offers, dict) and 'price' in offers:
                                price = float(str(offers['price']).replace(',', '.'))
                                if 0.01 <= price <= 1000000:
                                    return price
            except Exception:
                pass
        
        # Strategy 2: Meta tags (og:price, product:price)
        for prop in ['og:price:amount', 'product:price:amount', 'twitter:data1']:
            meta_price = soup.find('meta', property=prop) or soup.find('meta', attrs={'name': prop})
            if meta_price and meta_price.get('content'):
                try:
                    price_str = re.sub(r'[^\d.,]', '', meta_price['content'])
                    price = float(price_str.replace(',', '.'))
                    if 0.01 <= price <= 1000000:
                        return price
                except Exception:
                    pass
        
        # Strategy 3: Common price CSS classes/IDs/attributes
        price_selectors = [
            {'class': re.compile(r'(price|Price|PRICE|fiyat|Fiyat|FIYAT|cost|Cost)', re.IGNORECASE)},
            {'id': re.compile(r'(price|Price|PRICE|fiyat|Fiyat|FIYAT)', re.IGNORECASE)},
            {'itemprop': 'price'},
            {'data-price': True},
            {'data-product-price': True},
        ]
        
        for selector in price_selectors:
            elements = soup.find_all(attrs=selector, limit=20)
            for elem in elements:
                # Skip if element is hidden
                style = elem.get('style', '')
                if 'display:none' in style or 'display: none' in style:
                    continue
                
                text = elem.get_text(strip=True)
                # Extract price with various formats
                patterns = [
                    r'[\$€₺£¥]\s*(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)',  # $1,234.56 or $1.234,56
                    r'(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)\s*[\$€₺£¥TL]',  # 1,234.56$ or 1.234,56 TL
                    r'(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2}))',  # 1,234.56 or 1.234,56
                ]
                
                for pattern in patterns:
                    price_match = re.search(pattern, text)
                    if price_match:
                        try:
                            price_str = price_match.group(1)
                            # Detect currency
                            curr_match = re.search(r'([\$€₺£¥]|TL|USD|EUR|GBP)', text)
                            detected_currency = curr_match.group(1) if curr_match else 'USD'
                            
                            # Determine decimal separator
                            if ',' in price_str and '.' in price_str:
                                # Both present - last one is decimal
                                if price_str.rindex(',') > price_str.rindex('.'):
                                    price_str = price_str.replace('.', '').replace(',', '.')
                                else:
                                    price_str = price_str.replace(',', '')
                            elif ',' in price_str:
                                # Only comma - could be thousands or decimal
                                if price_str.count(',') == 1 and len(price_str.split(',')[1]) == 2:
                                    price_str = price_str.replace(',', '.')
                                else:
                                    price_str = price_str.replace(',', '')
                            
                            price = float(price_str)
                            if 0.01 <= price <= 1000000:
                                rate = CURRENCY_TO_USD.get(detected_currency, 1.0)
                                return price * rate
                        except Exception:
                            pass
        
        # Strategy 4: Regex on full text content (last resort)
        price_patterns = [
            r'(?:Price|price|PRICE|Fiyat|fiyat|FIYAT)[\s:]*[\$€₺£¥]?\s*(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)',
            r'[\$€₺£¥]\s*(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)',
            r'(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{2})?)\s*(?:TL|USD|EUR|GBP|₺|\$|€)',
        ]
        
        for pattern in price_patterns:
            matches = re.finditer(pattern, text_content[:3000])
            for match in matches:
                try:
                    price_str = match.group(1)
                    # Detect currency from surrounding text
                    context_start = max(0, match.start() - 10)
                    context_end = min(len(text_content), match.end() + 10)
                    context = text_content[context_start:context_end]
                    curr_match = re.search(r'([\$€₺£¥]|TL|USD|EUR|GBP)', context)
                    detected_currency = curr_match.group(1) if curr_match else 'USD'
                    
                    # Same decimal separator logic
                    if ',' in price_str and '.' in price_str:
                        if price_str.rindex(',') > price_str.rindex('.'):
                            price_str = price_str.replace('.', '').replace(',', '.')
                        else:
                            price_str = price_str.replace(',', '')
                    elif ',' in price_str:
                        if price_str.count(',') == 1 and len(price_str.split(',')[1]) == 2:
                            price_str = price_str.replace(',', '.')
                        else:
                            price_str = price_str.replace(',', '')
                    
                    price = float(price_str)
                    if 0.01 <= price <= 1000000:
                        rate = CURRENCY_TO_USD.get(detected_currency, 1.0)
                        return price * rate
                except Exception:
                    pass
        
        return None

    def _extract_images_data(self, soup, page_url: str) -> list[dict]:
        """Extract images with metadata and return as list of dicts (no DB writes)."""
        results = []
        for img in soup.find_all('img', src=True):
            img_url = urljoin(page_url, img['src'])
            if not img_url.startswith('http'):
                continue

            img_alt = img.get('alt', '') or ''
            width = _parse_dimension(img.get('width')) or _parse_dimension(img.get('data-width'))
            height = _parse_dimension(img.get('height')) or _parse_dimension(img.get('data-height'))

            if not width and img.get('srcset'):
                for part in str(img.get('srcset', '')).split(','):
                    part = part.strip()
                    match = re.search(r'(\d+)w', part)
                    if match:
                        width = int(match.group(1))
                        break

            fmt = _get_image_format(img_url)
            has_transparency = fmt in TRANSPARENT_FORMATS
            url_lower = img_url.lower()
            alt_lower = img_alt.lower()
            is_grayscale = any(keyword in url_lower or keyword in alt_lower 
                             for keyword in ['gray', 'grey', 'bw', 'black-white', 'blackwhite', 'monochrome', 'grayscale', 'greyscale'])

            results.append({
                "url": img_url, "alt": img_alt, "width": width, "height": height,
                "format": fmt, "has_transparency": has_transparency, "is_grayscale": is_grayscale,
            })

        # Also extract from <picture> / <source> elements
        for source in soup.find_all('source', srcset=True):
            parent = source.parent
            if parent and parent.name == 'picture':
                srcset = source.get('srcset', '')
                if srcset:
                    src_url = srcset.split(',')[0].split()[0]
                    img_url = urljoin(page_url, src_url)
                    if img_url.startswith('http'):
                        fmt = _get_image_format(img_url)
                        url_lower = img_url.lower()
                        is_grayscale = any(keyword in url_lower for keyword in ['gray', 'grey', 'bw', 'black-white', 'blackwhite', 'monochrome'])
                        results.append({
                            "url": img_url, "alt": "", "width": None, "height": None,
                            "format": fmt, "has_transparency": fmt in TRANSPARENT_FORMATS, "is_grayscale": is_grayscale,
                        })
        return results

    def _extract_videos_data(self, soup, page_url: str) -> list[dict]:
        """Extract videos and return as list of dicts (no DB writes)."""
        results = []
        page_title = soup.title.string if soup.title else ""

        # 1. <video> tags
        for video in soup.find_all('video'):
            sources = []
            if video.get('src'):
                sources.append(video['src'])
            for source in video.find_all('source', src=True):
                sources.append(source['src'])
            if not sources:
                continue

            vid_url = urljoin(page_url, sources[0])
            if not vid_url.startswith('http'):
                continue

            poster = video.get('poster', '')
            if poster:
                poster = urljoin(page_url, poster)

            vid_title = video.get('title', '') or video.get('alt', '')
            if not vid_title:
                parent = video.parent
                if parent:
                    heading = parent.find(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
                    if heading:
                        vid_title = heading.get_text(strip=True)
            if not vid_title:
                vid_title = page_title

            duration = _parse_duration(video.get('duration', ''))
            results.append({"url": vid_url, "title": vid_title, "thumbnail": poster if poster.startswith('http') else None, "duration": duration})

        # 2. YouTube/Vimeo iframes
        for iframe in soup.find_all('iframe', src=True):
            iframe_src = iframe.get('src', '')
            yt_match = YOUTUBE_RE.search(iframe_src)
            if yt_match:
                video_id = yt_match.group(1)
                vid_url = f"https://www.youtube.com/watch?v={video_id}"
                thumbnail = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"
                vid_title = iframe.get('title', '') or page_title
                results.append({"url": vid_url, "title": vid_title, "thumbnail": thumbnail, "duration": ""})
                continue

            vm_match = VIMEO_RE.search(iframe_src)
            if vm_match:
                video_id = vm_match.group(1)
                vid_url = f"https://vimeo.com/{video_id}"
                vid_title = iframe.get('title', '') or page_title
                results.append({"url": vid_url, "title": vid_title, "thumbnail": None, "duration": ""})

        # 3. Open Graph video meta tags
        og_video = soup.find('meta', property='og:video')
        if og_video and og_video.get('content'):
            vid_url = og_video['content']
            if vid_url.startswith('http'):
                og_title = soup.find('meta', property='og:title')
                og_image = soup.find('meta', property='og:image')
                og_duration = soup.find('meta', property='video:duration') or soup.find('meta', property='og:video:duration')
                vid_title = og_title['content'] if og_title and og_title.get('content') else page_title
                thumbnail = og_image['content'] if og_image and og_image.get('content') else None
                duration = _parse_duration(og_duration['content'] if og_duration else '')
                results.append({"url": vid_url, "title": vid_title, "thumbnail": thumbnail, "duration": duration})

        return results
