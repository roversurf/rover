"""
Admin / Stats API Router
Provides endpoints for monitoring crawler progress, database stats, and system health.
"""
import time
from fastapi import APIRouter
from lib.db import get_db_connection
from lib.search_engine import get_es_client, INDEX_NAME

router = APIRouter()


@router.get("/admin/stats")
async def get_system_stats():
    """Get comprehensive system statistics."""
    start = time.time()
    stats = {
        "database": {},
        "elasticsearch": {},
        "crawler": {},
    }

    # ── Database Stats ──
    try:
        async with get_db_connection() as conn:
            # Table counts
            pages = await conn.fetchval("SELECT COUNT(*) FROM pages")
            images = await conn.fetchval("SELECT COUNT(*) FROM images")
            videos = await conn.fetchval("SELECT COUNT(*) FROM videos")
            keywords = await conn.fetchval("SELECT COUNT(*) FROM keywords")

            # Recent crawl activity
            recent_24h = await conn.fetchval(
                "SELECT COUNT(*) FROM pages WHERE crawled_at >= NOW() - INTERVAL '24 hours'"
            )
            recent_1h = await conn.fetchval(
                "SELECT COUNT(*) FROM pages WHERE crawled_at >= NOW() - INTERVAL '1 hour'"
            )

            # Domain diversity
            unique_domains = await conn.fetchval(
                "SELECT COUNT(DISTINCT SUBSTRING(url FROM '://([^/]+)')::text) FROM pages"
            )

            # Top domains
            top_domains = await conn.fetch("""
                SELECT SUBSTRING(url FROM '://([^/]+)')::text AS domain, COUNT(*) as count
                FROM pages
                GROUP BY domain
                ORDER BY count DESC
                LIMIT 10
            """)

            # Last crawled page
            last_crawled = await conn.fetchrow(
                "SELECT url, title, crawled_at FROM pages ORDER BY crawled_at DESC LIMIT 1"
            )

            # DB size
            db_size = await conn.fetchval(
                "SELECT pg_size_pretty(pg_database_size(current_database()))"
            )

            # Pages with price (shopping data)
            pages_with_price = await conn.fetchval(
                "SELECT COUNT(*) FROM pages WHERE price IS NOT NULL AND price > 0"
            )

            stats["database"] = {
                "pages": pages,
                "images": images,
                "videos": videos,
                "keywords": keywords,
                "pages_with_price": pages_with_price,
                "unique_domains": unique_domains,
                "crawled_last_1h": recent_1h,
                "crawled_last_24h": recent_24h,
                "db_size": db_size,
                "top_domains": [
                    {"domain": r["domain"], "count": r["count"]} for r in top_domains
                ],
                "last_crawled": {
                    "url": last_crawled["url"] if last_crawled else None,
                    "title": last_crawled["title"] if last_crawled else None,
                    "crawled_at": str(last_crawled["crawled_at"]) if last_crawled else None,
                } if last_crawled else None,
            }
    except Exception as e:
        stats["database"] = {"error": str(e)}

    # ── Elasticsearch Stats ──
    try:
        es = get_es_client()
        es_stats = await es.indices.stats(index=INDEX_NAME)
        index_stats = es_stats["indices"].get(INDEX_NAME, {}).get("total", {})

        es_count = await es.count(index=INDEX_NAME)

        stats["elasticsearch"] = {
            "documents": es_count["count"],
            "size_bytes": index_stats.get("store", {}).get("size_in_bytes", 0),
            "size_human": _human_size(index_stats.get("store", {}).get("size_in_bytes", 0)),
            "search_total": index_stats.get("search", {}).get("query_total", 0),
            "index_total": index_stats.get("indexing", {}).get("index_total", 0),
        }
    except Exception as e:
        stats["elasticsearch"] = {"error": str(e)}

    # ── API Analytics Stats ──
    try:
        async with get_db_connection() as conn:
            total_api = await conn.fetchval("SELECT COUNT(*) FROM api_analytics")
            last_24h_api = await conn.fetchval(
                "SELECT COUNT(*) FROM api_analytics WHERE created_at >= NOW() - INTERVAL '24 hours'"
            )
            
            top_sources = await conn.fetch("""
                SELECT r_src, COUNT(*) as count 
                FROM api_analytics 
                WHERE r_src IS NOT NULL 
                GROUP BY r_src 
                ORDER BY count DESC 
                LIMIT 5
            """)
            
            top_clients = await conn.fetch("""
                SELECT r_cli, COUNT(*) as count 
                FROM api_analytics 
                WHERE r_cli IS NOT NULL 
                GROUP BY r_cli 
                ORDER BY count DESC 
                LIMIT 5
            """)

            top_platforms = await conn.fetch("""
                SELECT r_ua, COUNT(*) as count
                FROM api_analytics
                WHERE r_ua IS NOT NULL
                GROUP BY r_ua
                ORDER BY count DESC
                LIMIT 5
            """)

            stats["api_analytics"] = {
                "total_requests": total_api,
                "requests_last_24h": last_24h_api,
                "top_sources": [
                    {"r_src": r["r_src"], "count": r["count"]} for r in top_sources
                ],
                "top_clients": [
                    {"r_cli": r["r_cli"], "count": r["count"]} for r in top_clients
                ],
                "top_platforms": [
                    {"r_ua": r["r_ua"], "count": r["count"]} for r in top_platforms
                ]
            }
    except Exception as e:
        stats["api_analytics"] = {"error": str(e)}

    elapsed = (time.time() - start) * 1000
    stats["took_ms"] = round(elapsed, 2)

    return stats


@router.get("/admin/health")
async def health_check():
    """Quick health check for all services."""
    health = {"status": "ok", "services": {}}

    # Database
    try:
        async with get_db_connection() as conn:
            await conn.fetchval("SELECT 1")
        health["services"]["database"] = "ok"
    except Exception as e:
        health["services"]["database"] = f"error: {e}"
        health["status"] = "degraded"

    # Elasticsearch
    try:
        es = get_es_client()
        if await es.ping():
            health["services"]["elasticsearch"] = "ok"
        else:
            health["services"]["elasticsearch"] = "unreachable"
            health["status"] = "degraded"
    except Exception as e:
        health["services"]["elasticsearch"] = f"error: {e}"
        health["status"] = "degraded"

    return health


@router.get("/admin/crawl-activity")
async def crawl_activity():
    """Get hourly crawl activity for the last 24 hours."""
    try:
        async with get_db_connection() as conn:
            rows = await conn.fetch("""
                SELECT 
                    date_trunc('hour', crawled_at) as hour,
                    COUNT(*) as pages_crawled
                FROM pages
                WHERE crawled_at >= NOW() - INTERVAL '24 hours'
                GROUP BY hour
                ORDER BY hour DESC
            """)

            return {
                "hourly_activity": [
                    {"hour": str(r["hour"]), "pages": r["pages_crawled"]}
                    for r in rows
                ]
            }
    except Exception as e:
        return {"error": str(e)}


def _human_size(size_bytes: int) -> str:
    """Convert bytes to human readable format."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"
