#!/usr/bin/env python3
"""
Rover Terminal Search — Interactive search across all Rover categories.

Usage:
    python3 tools/rover_search.py                              # Interactive mode
    python3 tools/rover_search.py "query"                      # One-shot web search
    python3 tools/rover_search.py "query" --tab images         # One-shot image search
    python3 tools/rover_search.py "query" --tab all            # One-shot all categories
"""
import asyncio
import argparse
import json
import os
import sys
import time
import httpx
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("ROVER_API_KEY")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")


def load_api_key():
    """Loads API key from CLI, ENV, or ~/.rover_key file."""
    global API_KEY
    # 1. Check home directory
    home_key = os.path.expanduser("~/.rover_key")
    if os.path.exists(home_key):
        try:
            with open(home_key, "r") as f:
                key = f.read().strip()
                if key:
                    API_KEY = key
        except Exception:
            pass

    # 2. Check local file
    if os.path.exists("api_key.txt"):
        try:
            with open("api_key.txt", "r") as f:
                key = f.read().strip()
                if key:
                    API_KEY = key
        except Exception:
            pass


async def init_services():
    """Checks if DB and ES are available. Returns status dict."""
    status = {"db": False, "es": False, "api": False}
    
    # 1. Check API
    if API_KEY:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                res = await client.get(f"{API_URL}/")
                if res.status_code == 200:
                    status["api"] = True
        except Exception:
            print(f"  {C.RED}Error: API Server unreachable ({API_URL}){C.RESET}")
        return status

    # 2. Check DB
    try:
        from lib.db import Database
        await Database.init_pool()
        status["db"] = True
    except Exception as e:
        print(f"  {C.RED}Error: PostgreSQL Database unreachable.{C.RESET}")

    # 3. Check ES
    try:
        from lib.search_engine import es
        if await es.ping():
            status["es"] = True
        else:
            print(f"  {C.RED}Error: ElasticSearch is down.{C.RESET}")
    except Exception:
        print(f"  {C.RED}Error: ElasticSearch connection failed.{C.RESET}")

    return status

sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# --- Colors ---
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    MAGENTA = "\033[95m"
    WHITE = "\033[97m"
    GRAY = "\033[90m"
    UNDERLINE = "\033[4m"
    BG_BLUE = "\033[44m"
    BG_GRAY = "\033[100m"


def clear_screen():
    os.system("clear" if os.name != "nt" else "cls")


def banner():
    print(f"\n{C.BOLD}{C.BLUE}  # ROVER TERMINAL SEARCH #{C.RESET}")


def header(title: str, color: str = C.BLUE):
    width = 60
    print(f"\n{color}{C.BOLD}{'=' * width}")
    print(f"  {title}")
    print(f"{'=' * width}{C.RESET}")


def divider():
    print(f"{C.GRAY}{'-' * 60}{C.RESET}")


TABS = ["web", "ai", "images", "videos", "news", "shopping"]
TAB_COLORS = {
    "web": C.BLUE, "images": C.GREEN, "videos": C.RED,
    "news": C.YELLOW, "shopping": C.MAGENTA, "ai": C.CYAN,
}


def print_tab_bar(active: str):
    parts = []
    for tab in TABS:
        color = TAB_COLORS.get(tab, C.WHITE)
        if tab == active:
            parts.append(f"{C.BOLD}{C.BG_BLUE}{C.WHITE} {tab.upper()} {C.RESET}")
        else:
            parts.append(f"{color} {tab} {C.RESET}")
    print(f"\n  {' | '.join(parts)}")
    print(f"  {C.DIM}Switch: /web /images /videos /news /shopping /ai | /quit to exit{C.RESET}")


# --- Search Functions ---
async def api_get(endpoint: str, params: dict):
    headers = {"X-API-Key": API_KEY} if API_KEY else {}
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(f"{API_URL}{endpoint}", params=params, headers=headers)
        if response.status_code == 401:
            print(f"  {C.RED}Error: Invalid or missing API Key.{C.RESET}")
            return None
        response.raise_for_status()
        return response.json()


async def search_web(query: str, limit: int):
    header("WEB SEARCH", C.BLUE)
    t0 = time.time()
    
    try:
        if API_KEY:
            result = await api_get("/api/search", {"q": query, "size": limit})
            if not result: return
        else:
            from lib.search_engine import search_pages
            result = await search_pages(query=query, offset=0, size=limit)
    except Exception as e:
        print(f"  {C.RED}Search failed: {e}{C.RESET}")
        return
        
    elapsed = (time.time() - t0) * 1000

    hits = result.get("hits", [])
    total = result.get("total", 0)
    total_val = total["value"] if isinstance(total, dict) else total

    print(f"{C.DIM}  {total_val} results in {elapsed:.0f}ms{C.RESET}\n")

    for i, hit in enumerate(hits, 1):
        print(f"  {C.BOLD}{C.WHITE}{i}. {hit['title']}{C.RESET}")
        print(f"     {C.CYAN}{C.UNDERLINE}{hit['url']}{C.RESET}")
        snippet = (hit.get("snippet") or "")[:200]
        if snippet:
            print(f"     {C.GRAY}{snippet}{C.RESET}")
        if hit.get("price"):
            print(f"     {C.GREEN}${hit['price']:.2f}{C.RESET}")
        print()


async def search_images(query: str, limit: int):
    header("IMAGE SEARCH", C.GREEN)
    t0 = time.time()
    
    try:
        if API_KEY:
            rows = await api_get("/api/search/images", {"q": query, "size": limit})
            if rows is None: return
        else:
            from lib.db import get_db_connection
            async with get_db_connection() as conn:
                rows = await conn.fetch("""
                    SELECT i.url, i.alt, i.width, i.height, i.format, p.url as page_url, p.title as page_title
                    FROM images i
                    JOIN pages p ON i.page_id = p.id
                    JOIN page_word_frequency pwf ON p.id = pwf.page_id
                    JOIN keywords k ON pwf.word_id = k.id
                    WHERE k.word = ANY($1)
                    GROUP BY i.id, i.url, i.alt, i.width, i.height, i.format, p.url, p.title
                    ORDER BY SUM(pwf.frequency) DESC
                    LIMIT $2
                """, query.lower().split(), limit)
    except Exception as e:
        print(f"  {C.RED}Image search failed: {e}{C.RESET}")
        return
            
    elapsed = (time.time() - t0) * 1000
    print(f"{C.DIM}  {len(rows)} images in {elapsed:.0f}ms{C.RESET}\n")

    for i, row in enumerate(rows, 1):
        dims = f"{row['width']}x{row['height']}" if row.get('width') and row.get('height') else "unknown"
        print(f"  {C.BOLD}{C.WHITE}{i}. {row['alt'] or 'No alt text'}{C.RESET}")
        print(f"     {C.GREEN}{C.UNDERLINE}{row['url']}{C.RESET}")
        print(f"     {C.DIM}Page: {row.get('page_title', 'Unknown')} | {dims} | {row.get('format', 'unknown')}{C.RESET}")
        print()


async def search_videos(query: str, limit: int):
    header("VIDEO SEARCH", C.RED)
    t0 = time.time()
    
    try:
        if API_KEY:
            rows = await api_get("/api/search/videos", {"q": query, "size": limit})
            if rows is None: return
        else:
            from lib.db import get_db_connection
            async with get_db_connection() as conn:
                rows = await conn.fetch("""
                    SELECT v.url, v.title, v.thumbnail_url, v.duration, p.url as page_url
                    FROM videos v
                    JOIN pages p ON v.page_id = p.id
                    JOIN page_word_frequency pwf ON p.id = pwf.page_id
                    JOIN keywords k ON pwf.word_id = k.id
                    WHERE k.word = ANY($1)
                    GROUP BY v.id, v.url, v.title, v.thumbnail_url, v.duration, p.url
                    ORDER BY SUM(pwf.frequency) DESC
                    LIMIT $2
                """, query.lower().split(), limit)
    except Exception as e:
        print(f"  {C.RED}Video search failed: {e}{C.RESET}")
        return
            
    elapsed = (time.time() - t0) * 1000
    print(f"{C.DIM}  {len(rows)} videos in {elapsed:.0f}ms{C.RESET}\n")

    for i, row in enumerate(rows, 1):
        duration = row.get('duration') or ""
        if duration and str(duration).isdigit():
            secs = int(duration)
            duration = f"{secs // 60}:{secs % 60:02d}"
        print(f"  {C.BOLD}{C.WHITE}{i}. {row['title']}{C.RESET}")
        print(f"     {C.RED}{C.UNDERLINE}{row['url']}{C.RESET}")
        if duration:
            print(f"     {C.DIM}Duration: {duration}{C.RESET}")
        print()


async def search_news(query: str, limit: int):
    header("NEWS SEARCH", C.YELLOW)
    t0 = time.time()
    
    try:
        if API_KEY:
            result = await api_get("/api/search/news", {"q": query, "size": limit})
            if not result: return
        else:
            from lib.search_engine import search_pages
            result = await search_pages(query=query, offset=0, size=limit, date_filter="week")
    except Exception as e:
        print(f"  {C.RED}News search failed: {e}{C.RESET}")
        return
        
    elapsed = (time.time() - t0) * 1000
    hits = result.get("hits", [])
    print(f"{C.DIM}  {len(hits)} news results in {elapsed:.0f}ms{C.RESET}\n")

    for i, hit in enumerate(hits, 1):
        print(f"  {C.BOLD}{C.WHITE}{i}. {hit['title']}{C.RESET}")
        print(f"     {C.YELLOW}{C.UNDERLINE}{hit['url']}{C.RESET}")
        snippet = (hit.get("snippet") or "")[:200]
        if snippet:
            print(f"     {C.GRAY}{snippet}{C.RESET}")
        print()


async def search_shopping(query: str, limit: int):
    header("SHOPPING SEARCH", C.MAGENTA)
    t0 = time.time()
    
    try:
        if API_KEY:
            result = await api_get("/api/search/shopping", {"q": query, "size": limit})
            if not result: return
        else:
            from lib.search_engine import search_pages
            result = await search_pages(query=query, offset=0, size=limit, extra_filters=[{"range": {"price": {"gt": 0}}}])
    except Exception as e:
        print(f"  {C.RED}Shopping search failed: {e}{C.RESET}")
        return
        
    elapsed = (time.time() - t0) * 1000
    hits = result.get("hits", [])
    print(f"{C.DIM}  {len(hits)} shopping results in {elapsed:.0f}ms{C.RESET}\n")

    for i, hit in enumerate(hits, 1):
        price = hit.get("price")
        price_str = f" {C.GREEN}${price:.2f}{C.RESET}" if price else ""
        print(f"  {C.BOLD}{C.WHITE}{i}. {hit['title']}{price_str}{C.RESET}")
        print(f"     {C.MAGENTA}{C.UNDERLINE}{hit['url']}{C.RESET}")
        print()


async def search_ai(query: str, limit: int):
    header("AI SEARCH (Cortex)", C.CYAN)
    try:
        import httpx
        from dotenv import load_dotenv
        load_dotenv()

        api_url = os.getenv("API_URL", "http://127.0.0.1:8000")
        t0 = time.time()
        full_response = ""

        headers = {"X-API-Key": API_KEY} if API_KEY else {}
        async with httpx.AsyncClient(timeout=60) as client:
            # The AI endpoint returns SSE (text/event-stream), not JSON
            async with client.stream("GET", f"{API_URL}/api/search/ai", params={"q": query}, headers=headers) as stream:
                elapsed = (time.time() - t0) * 1000
                print(f"{C.DIM}  AI response in {elapsed:.0f}ms{C.RESET}\n")

                async for chunk in stream.aiter_text():
                    # SSE sends raw text tokens (not data: prefixed in this case)
                    if chunk:
                        full_response += chunk

        if full_response.strip():
            # Word-wrap the answer
            words = full_response.split()
            line = "  "
            for word in words:
                if len(line) + len(word) > 78:
                    print(f"{C.WHITE}{line}{C.RESET}")
                    line = "  "
                line += word + " "
            if line.strip():
                print(f"{C.WHITE}{line}{C.RESET}")
        else:
            print(f"  {C.GRAY}No AI response available.{C.RESET}")
    except ImportError:
        print(f"  {C.RED}httpx not installed. Run: pip install httpx python-dotenv{C.RESET}")
    except Exception as e:
        print(f"  {C.RED}AI search error: {e}{C.RESET}")


TAB_FUNCS = {
    "web": search_web, "images": search_images, "videos": search_videos,
    "news": search_news, "shopping": search_shopping, "ai": search_ai,
}


async def run_search(tab: str, query: str, limit: int):
    if tab == "all":
        for t in TABS:
            await TAB_FUNCS[t](query, limit)
    else:
        await TAB_FUNCS[tab](query, limit)


# --- Interactive Mode ---
async def interactive_mode(initial_query: str = None, initial_tab: str = "web", limit: int = 10):
    load_api_key()
    status = await init_services()

    current_tab = initial_tab
    current_query = initial_query

    clear_screen()
    banner()
    
    if not API_KEY and not status["db"]:
        print(f"  {C.RED}Error: No services found (API/DB). Please start the server or use an API Key.{C.RESET}\n")

    if current_query:
        print_tab_bar(current_tab)
        print(f"\n  {C.DIM}Query:{C.RESET} {C.WHITE}{C.BOLD}{current_query}{C.RESET}")
        await run_search(current_tab, current_query, limit)

    while True:
        divider()
        print_tab_bar(current_tab)
        try:
            user_input = input(f"\n  {C.BOLD}{C.BLUE}rover>{C.RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n  {C.DIM}Goodbye.{C.RESET}\n")
            break

        if not user_input:
            continue

        # Commands
        if user_input.lower() in ("/quit", "/exit", "/q", "quit", "exit"):
            print(f"\n  {C.DIM}Goodbye.{C.RESET}\n")
            break

        if user_input.lower() in ("/clear", "clear", "/c"):
            clear_screen()
            banner()
            continue

        # Tab switch
        if user_input.startswith("/"):
            tab_name = user_input[1:].lower().strip()
            if tab_name in TABS or tab_name == "all":
                current_tab = tab_name
                print(f"  {C.GREEN}Switched to {tab_name.upper()}{C.RESET}")
                if current_query:
                    await run_search(current_tab, current_query, limit)
                continue
            else:
                print(f"  {C.RED}Unknown tab: {tab_name}. Use: {', '.join(TABS)}, all{C.RESET}")
                continue

        # New query
        current_query = user_input
        await run_search(current_tab, current_query, limit)

    if not API_KEY:
        from lib.db import Database
        await Database.close_pool()


# --- Main ---
async def main():
    parser = argparse.ArgumentParser(
        description="Rover Terminal Search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  rover_search.py                                   # Interactive mode
  rover_search.py "python tutorial"                  # One-shot web search
  rover_search.py "laptop" --tab shopping            # One-shot shopping
  rover_search.py "news today" --tab all --limit 3   # All categories
        """
    )
    parser.add_argument("query", nargs="?", default=None, help="Search query (omit for interactive mode)")
    parser.add_argument("--tab", default="web",
                        choices=["web", "images", "videos", "news", "shopping", "ai", "all"],
                        help="Search category (default: web)")
    parser.add_argument("--limit", type=int, default=10, help="Max results per category (default: 10)")
    parser.add_argument("--json", action="store_true", help="Output raw JSON (web tab only)")
    parser.add_argument("--api-key", help="API Key for authentication (or set ROVER_API_KEY env var)")
    parser.add_argument("-i", "--interactive", action="store_true", help="Force interactive mode")

    args = parser.parse_args()

    if args.api_key:
        global API_KEY
        API_KEY = args.api_key
    else:
        load_api_key()

    # Initial status check
    status = await init_services()

    # JSON one-shot mode
    if args.json and args.query:
        if not API_KEY and not status["es"]:
            print(f"  {C.RED}Error: ES not available for JSON output.{C.RESET}")
            return
            
        if API_KEY:
            result = await api_get("/api/search", {"q": args.query, "size": args.limit})
        else:
            from lib.search_engine import search_pages
            result = await search_pages(query=args.query, offset=0, size=args.limit)
            
        for hit in result.get("hits", []):
            for k, v in hit.items():
                if hasattr(v, 'isoformat'):
                    hit[k] = v.isoformat()
        print(json.dumps(result, indent=2, ensure_ascii=False))
        await Database.close_pool()
        return

    # Interactive mode: no query or -i flag
    if args.interactive or args.query is None:
        await interactive_mode(initial_query=args.query, initial_tab=args.tab, limit=args.limit)
        return

    # One-shot mode
    banner()
    if not API_KEY and not status["db"]:
        print(f"  {C.RED}Error: No services to connect (DB/API Down).{C.RESET}\n")
        return

    print(f"  {C.DIM}Query: {C.WHITE}{args.query}{C.RESET}")

    await run_search(args.tab, args.query, args.limit)

    divider()
    print(f"  {C.DIM}Powered by Rover Search Engine{C.RESET}\n")

    if not API_KEY:
        from lib.db import Database
        await Database.close_pool()


if __name__ == "__main__":
    asyncio.run(main())
