"""
Favicon Migration: Add favicon_url column to pages table and backfill from real site HTML.
Run once on server: python3 tools/migrate_favicon.py
"""
import asyncio
import asyncpg
import os
import re
import httpx
from urllib.parse import urlparse, urljoin
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.getenv("DATABASE_URL", "postgresql://rover_user:vertex!roverbyfazbabapirooo234@127.0.0.1:5432/rover_db")


def _pick_best_from_html(html: str, origin: str) -> str | None:
    """Parse link tags from HTML and return the best favicon URL."""
    icons = []
    pattern = re.compile(r'<link\s+[^>]*rel=["\']([^"\']*icon[^"\']*)["\'][^>]*>', re.IGNORECASE)
    priority_map = {"apple-touch-icon": 5, "apple-touch-icon-precomposed": 4, "icon": 3, "shortcut icon": 2}

    for match in pattern.finditer(html[:32768]):
        tag = match.group(0)
        rel = match.group(1).lower().strip()
        href_m = re.search(r'href=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        if not href_m:
            continue
        href = href_m.group(1).strip()
        if not href or href.startswith("data:"):
            continue
        href = urljoin(origin + "/", href)

        sizes_m = re.search(r'sizes=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        size = 0
        if sizes_m:
            for part in sizes_m.group(1).lower().split():
                if "x" in part:
                    try:
                        w, h = part.split("x", 1)
                        size = max(size, int(w), int(h))
                    except (ValueError, IndexError):
                        pass

        p = priority_map.get(rel, 1)
        ext = 3 if ".svg" in href else (2 if ".png" in href else 1)
        icons.append((p, size, ext, href))

    if icons:
        icons.sort(reverse=True)
        return icons[0][3]
    return None


async def fetch_favicon(client: httpx.AsyncClient, url: str) -> str | None:
    """Fetch favicon from a site's HTML."""
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    try:
        resp = await client.get(origin, timeout=5.0)
        if resp.status_code < 400:
            best = _pick_best_from_html(resp.text, origin)
            if best:
                return best
        # Fallback: check /favicon.ico
        ico = await client.head(f"{origin}/favicon.ico", timeout=3.0)
        if ico.status_code < 400:
            return f"{origin}/favicon.ico"
    except Exception:
        pass
    return None


async def main():
    pool = await asyncpg.create_pool(DB_URL, min_size=2, max_size=10)

    # Step 1: Add column if not exists
    async with pool.acquire() as conn:
        await conn.execute("""
            ALTER TABLE pages ADD COLUMN IF NOT EXISTS favicon_url TEXT
        """)
        print("[OK] favicon_url column ensured")

    while True:
        # Step 2: Get all distinct domains without favicon
        async with pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT DISTINCT SPLIT_PART(SPLIT_PART(url, '://', 2), '/', 1) as domain,
                       MIN(url) as sample_url
                FROM pages
                WHERE favicon_url IS NULL
                GROUP BY domain
                LIMIT 500
            """)
            if not rows:
                print("\n[FINISHED] No more missing favicons found. ALL DOMAINS COMPLETED!", flush=True)
                break
            print(f"\n[INFO] ----------- Processing next batch of {len(rows)} domains -----------", flush=True)

        # Step 3: Fetch real favicons per domain
        results = {}
        async with httpx.AsyncClient(follow_redirects=True, verify=False, headers={"User-Agent": "RoverBot/1.0"}) as client:
            sem = asyncio.Semaphore(20)

            async def process(domain, sample_url):
                async with sem:
                    fav = await fetch_favicon(client, sample_url)
                    if fav:
                        results[domain] = fav
                        print(f"  [+] {domain} -> {fav}")
                    else:
                        # Last resort fallback
                        parsed = urlparse(sample_url)
                        fallback = f"{parsed.scheme}://{parsed.netloc}/favicon.ico"
                        results[domain] = fallback
                        print(f"  [~] {domain} -> {fallback} (fallback)")

            tasks = [process(r["domain"], r["sample_url"]) for r in rows]
            await asyncio.gather(*tasks, return_exceptions=True)

        # Step 4: Batch update DB
        print(f"\n[INFO] Saving {len(results)} domains to database (this may take a moment)...", flush=True)
        async with pool.acquire() as conn:
            for i, (domain, fav_url) in enumerate(results.items(), 1):
                print(f"  [DB {i:03d}/{len(results)}] Updating pages for {domain}...", flush=True)
                await conn.execute("""
                    UPDATE pages SET favicon_url = $1
                    WHERE favicon_url IS NULL
                    AND (url LIKE $2 OR url LIKE $3 OR url = $4 OR url = $5)
                """, fav_url, f"http://{domain}/%", f"https://{domain}/%", f"http://{domain}", f"https://{domain}")

        print(f"[OK] Batch of {len(results)} domains updated.", flush=True)
    await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
