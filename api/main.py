import os
import sys
import json
import time
import hashlib
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Callable

# --- LOG ROTATION & REDIRECTION ---
from lib.log_rotation import rotate_log
os.makedirs("logs", exist_ok=True)
_log_path = "logs/api.log"
rotate_log(_log_path)

class LogWriter:
    def __init__(self, file_path):
        self.file = open(file_path, "a", encoding="utf-8")
    def write(self, message):
        self.file.write(message)
        self.file.flush()
    def flush(self):
        self.file.flush()

_log_writer = LogWriter(_log_path)
sys.stdout = _log_writer
sys.stderr = _log_writer
# ----------------------------------

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from lib.db import Database
from lib.search_engine import ensure_index, close_es_client
from api.wiki import close_wiki_session

from api.routers import web, images, videos, news, ai_router, knowledge, utils, dictionary, translate, shopping, admin, reverse_image, track, submit, roveric, bangs, maps, accounts, storage, mail

# ─── Configuration ──────────────────────────────────────────
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "configs", "api.config")
with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

DEBUG = os.getenv("DEBUG", "False").lower() in ("true", "1", "yes")

# ─── Rate Limiter ───────────────────────────────────────────
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[CONFIG["rate_limits"].get("default", "240/minute")],
    storage_uri="memory://",
)


SECURITY_HEADERS_RAW = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"x-xss-protection", b"1; mode=block"),
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains; preload"),
    (b"content-security-policy",
     b"default-src 'self'; "
     b"script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
     b"style-src 'self' 'unsafe-inline'; "
     b"img-src 'self' data: https:; "
     b"font-src 'self' https://fonts.gstatic.com; "
     b"connect-src 'self' http://localhost:* https:; "
     b"frame-ancestors 'none'; "
     b"base-uri 'self'; "
     b"form-action 'self'; "
     b"upgrade-insecure-requests;"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"permissions-policy",
     b"camera=(), microphone=(), geolocation=(), "
     b"payment=(), usb=(), magnetometer=(), "
     b"gyroscope=(), accelerometer=(), interest-cohort=()"),
    (b"x-permitted-cross-domain-policies", b"none"),
    (b"cross-origin-embedder-policy", b"require-corp"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
]


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def inject_headers(message):
            if message["type"] == "http.response.start":
                # Bypass security headers for the proxy to prevent CSP blocks on external sites
                path = scope.get("path", "")
                if not path.startswith("/api/anonymous"):
                    headers = list(message.get("headers", []))
                    headers.extend(SECURITY_HEADERS_RAW)
                    message["headers"] = headers
            await send(message)

        await self.app(scope, receive, inject_headers)


class RequestSizeLimitMiddleware:
    MAX_BODY_SIZE = 10 * 1024 * 1024
    # Uploads have their own limits (checked again while streaming to disk).
    UPLOAD_LIMITS = {
        "/api/storage/upload": int(os.getenv("STORAGE_MAX_FILE_MB", "512")) * 1024 * 1024 + 1024 * 1024,
        "/api/mail/attachments": 26 * 1024 * 1024,
    }

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers", []))
            content_length = headers.get(b"content-length")
            limit = self.UPLOAD_LIMITS.get(scope.get("path", ""), self.MAX_BODY_SIZE)
            if content_length and int(content_length) > limit:
                await send({
                    "type": "http.response.start",
                    "status": 413,
                    "headers": [(b"content-type", b"application/json")],
                })
                await send({
                    "type": "http.response.body",
                    "body": b'{"detail": "Request body too large"}',
                })
                return
        await self.app(scope, receive, send)


# ─── Lifespan ───────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Initializing Database Connection Pool...")
    await Database.init_pool()
    print("Initializing Hot Cache table...")
    try:
        from lib.search_cache import _ensure_table
        await _ensure_table()
        print("  Hot Cache table ready.")
    except Exception as e:
        print(f"[HOTCACHE] Warning: Could not init hot cache table: {e}")
    print("Initializing ElasticSearch...")
    try:
        await ensure_index()
    except Exception as e:
        print(f"[ES] Warning: Could not connect to ElasticSearch: {e}")
    try:
        from lib import cache as _cache
        await _cache.ensure_table()
        print("  Result cache table ready.")
    except Exception as e:
        print(f"[CACHE] Warning: Could not init result cache table: {e}")

    # Expand default asyncio executor so concurrent searches don't queue up
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    loop = asyncio.get_event_loop()
    loop.set_default_executor(ThreadPoolExecutor(max_workers=200))

    # Warm up connections. No external engines here: a warm-up search used to
    # spend paid API quota on every restart of every worker.
    try:
        from lib.search_engine import search_pages
        from api.spellcheck import spell_checker
        try:
            await asyncio.wait_for(spell_checker.check("warmup", "en"), timeout=2.0)
        except Exception:
            pass
        try:
            await asyncio.wait_for(search_pages(query="warmup", offset=0, size=1), timeout=3.0)
        except Exception:
            pass
        # First lookups per worker used to be slow (table checks, connections):
        # do them now so the first real search gets its knowledge panel and PAA.
        try:
            from api.wiki import cached_summary
            from api.ai import cached_paa
            await asyncio.wait_for(asyncio.gather(cached_summary("warmup"), cached_paa("warmup", "tr")), 3.0)
        except Exception:
            pass
        print("Warm-up complete.")
    except Exception as e:
        print(f"[WARMUP] Warning: {e}")

    # Keep autocomplete provider connections warm in every worker.
    warm_task = None
    try:
        from api.routers.utils import warm_suggest_connections
        warm_task = asyncio.create_task(warm_suggest_connections())
    except Exception as e:
        print(f"[SUGGEST] Warning: {e}")

    # rover_search_bot: starts by default; only one worker wins the lock and runs it.
    bot_task = None
    try:
        from lib import search_bot
        bot_task = asyncio.create_task(search_bot.run_forever())
    except Exception as e:
        print(f"[BOT] Warning: could not start rover_search_bot: {e}")

    # ── Keepalive: Ping roversurf.com every 60s to prevent cold starts ──
    import aiohttp

    async def keepalive_loop():
        async with aiohttp.ClientSession() as session:
            while True:
                try:
                    await asyncio.sleep(60)
                    async with session.get("https://roversurf.com/api/", timeout=aiohttp.ClientTimeout(total=10)) as resp:
                        print(f"[KEEPALIVE] pinged roversurf.com/api/ -> {resp.status}")
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    print(f"[KEEPALIVE] error: {e}")

    keepalive_task = asyncio.create_task(keepalive_loop())
    print("Keepalive task started (60s interval).")

    yield
    
    # Cancel background tasks on shutdown
    if bot_task:
        bot_task.cancel()
    if warm_task:
        warm_task.cancel()
    keepalive_task.cancel()
    try:
        await keepalive_task
    except asyncio.CancelledError:
        pass
    print("Keepalive task stopped.")
    
    print("Closing connections...")
    await Database.close_pool()
    await close_es_client()
    await close_wiki_session()


# ─── Application ────────────────────────────────────────────
app = FastAPI(
    title="Rover Search Engine API",
    description="Backend API for Rover Search Engine — Web, Image, Video, News, AI, Dictionary, Knowledge Panel",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if DEBUG else None,
    redoc_url="/redoc" if DEBUG else None,
)

# Attach rate limiter state
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ─── Middleware Stack ───────────────────────────────────────
# Registration order is reversed in Starlette: last registered = first executed.
# Execution order: RequestSizeLimit → SecurityHeaders → TrustedHost → CORS → App

# 1. CORS (innermost — runs last)
ALLOWED_ORIGINS = CONFIG.get("cors_origins", ["http://localhost:3000"])
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "Accept-Language", "X-Rover-Client"],
)

# 2. Security headers (pure ASGI — no body buffering)
app.add_middleware(SecurityHeadersMiddleware)

# 3. Request size limiter (pure ASGI — no body buffering)
app.add_middleware(RequestSizeLimitMiddleware)


_ip_violations: dict[str, list[float]] = defaultdict(list)
_banned_ips: set[str] = set()
_BAN_THRESHOLD = 10  # violations before ban
_BAN_WINDOW = 300    # seconds to track violations

# SQL injection patterns to detect in query strings
_SQL_PATTERNS = [
    "union select", "union all select", "' or '1'='1", "' or 1=1",
    "drop table", "delete from", "insert into", "update set",
    "exec(", "execute(", "xp_cmdshell", "sp_executesql",
    "<script", "javascript:", "onerror=", "onload=",
    "../", "..%2f", "..\\", "..%5c",
]


class AttackDetectionMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Get client IP
        client = scope.get("client")
        ip = client[0] if client else "unknown"

        # Check if IP is banned
        if ip in _banned_ips:
            await self._reject(send, 403, b'{"detail": "Access denied"}')
            return

        path = scope.get("path", "")
        
        # Bypass attack detection for the proxy, since it fetches external URLs 
        # that may legitimately contain javascript:, ../, etc.
        if path.startswith("/api/anonymous"):
            await self.app(scope, receive, send)
            return

        query_string = scope.get("query_string", b"").decode("utf-8", errors="ignore").lower()
        headers = dict(scope.get("headers", []))

        violation = False

        # 1. Path traversal detection
        if ".." in path or "%2e%2e" in path.lower():
            violation = True

        # 2. SQL injection / XSS detection in query string. Not for search-style
        # endpoints: people legitimately search for "insert into", "<script>"
        # or "../" (and every query here is parameterised anyway). Blocking
        # them returned 403s and even banned the IP after 10 such searches.
        free_text = path.startswith(("/api/search", "/api/suggest", "/api/knowledge", "/api/dictionary",
                                     "/api/translate", "/api/maps", "/api/bangs"))
        if query_string and not free_text:
            combined = query_string.lower()
            if len(combined) > 2048:
                violation = True
            for pattern in _SQL_PATTERNS:
                if pattern in combined:
                    violation = True
                    break

        # 3. Null byte injection
        if "\x00" in path or "%00" in path:
            violation = True

        if violation:
            # Track violations per IP
            now = time.time()
            _ip_violations[ip].append(now)
            # Cleanup old entries
            _ip_violations[ip] = [t for t in _ip_violations[ip] if now - t < _BAN_WINDOW]
            if len(_ip_violations[ip]) >= _BAN_THRESHOLD:
                _banned_ips.add(ip)
                print(f"[SECURITY] Auto-banned IP: {ip} after {_BAN_THRESHOLD} violations")
            await self._reject(send, 403, b'{"detail": "Forbidden: Suspicious request detected"}')
            return

        await self.app(scope, receive, send)

    async def _reject(self, send, status: int, body: bytes):
        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json")],
        })
        await send({
            "type": "http.response.body",
            "body": body,
        })


# 4. Attack detection (outermost layer — runs first)
app.add_middleware(AttackDetectionMiddleware)


# ─── Health Check ───────────────────────────────────────────
@app.get("/", tags=["Health"])
@limiter.limit(CONFIG["rate_limits"].get("health", "60/minute"))
async def root(request: Request):
    return {
        "status": "ok",
        "service": "Rover API",
        "version": "1.0.0",
    }


# ─── Search Endpoints ──────────────────────────────────────
app.include_router(roveric.router,   prefix="/api", tags=["Search"])
app.include_router(web.router,           prefix="/api", tags=["Search"])

app.include_router(images.router,        prefix="/api", tags=["Search"])
app.include_router(videos.router,        prefix="/api", tags=["Search"])
app.include_router(news.router,          prefix="/api", tags=["Search"])
app.include_router(shopping.router,      prefix="/api", tags=["Search"])
app.include_router(maps.router,          prefix="/api", tags=["Search"])
app.include_router(reverse_image.router, prefix="/api", tags=["Search"])
app.include_router(ai_router.router,     prefix="/api", tags=["AI"])

# ─── Content Endpoints ─────────────────────────────────────
app.include_router(knowledge.router,     prefix="/api", tags=["Content"])
app.include_router(dictionary.router,    prefix="/api", tags=["Content"])
app.include_router(translate.router,     prefix="/api", tags=["Content"])

# ─── Utility Endpoints ─────────────────────────────────────
app.include_router(utils.router,         prefix="/api", tags=["Utility"])
app.include_router(track.router,         prefix="/api", tags=["Tracking"])
app.include_router(bangs.router,         prefix="/api", tags=["Utility"])

# ─── Admin/Monitoring Endpoints ────────────────────────────
app.include_router(admin.router,         prefix="/api", tags=["Admin"])

# ─── URL Submission Endpoint ───────────────────────────────
app.include_router(submit.router,        prefix="/api", tags=["Submission"])

# ─── Accounts & developer keys ─────────────────────────────
app.include_router(accounts.router,      prefix="/api", tags=["Accounts"])
app.include_router(storage.router,       prefix="/api", tags=["Storage"])
app.include_router(mail.router,          prefix="/api", tags=["Mail"])
