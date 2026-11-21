import asyncpg
import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

class Database:
    _pool = None

    @classmethod
    async def init_pool(cls):
        print(f"[DB DEBUG] Entering init_pool. Current _pool status: {cls._pool is not None}", flush=True)
        if cls._pool is None:
            try:
                # Masking password for log security while showing other URL details
                masked_url = DATABASE_URL
                if DATABASE_URL and "@" in DATABASE_URL:
                    parts = DATABASE_URL.split("@")
                    masked_url = f"***@{parts[1]}"
                
                print(f"[DB DEBUG] Attempting to create pool with URL: {masked_url}", flush=True)
                
                # Each uvicorn worker (and the search bot) owns one pool. Postgres
                # defaults to max_connections=100, so pools must stay small:
                # 4 workers x 20 = 80 leaves room for psql, crawler and backups.
                cls._pool = await asyncpg.create_pool(
                    DATABASE_URL,
                    min_size=int(os.getenv("DB_POOL_MIN", "2")),
                    max_size=int(os.getenv("DB_POOL_MAX", "20")),
                    command_timeout=30,
                    max_inactive_connection_lifetime=120,
                )
                print("[DB DEBUG] Pool created successfully. Acquiring connection for table check...", flush=True)
                
                async with cls._pool.acquire() as conn:
                    print("[DB DEBUG] Connection acquired. Executing CREATE TABLE for click_logs...", flush=True)
                    await run_ddl(conn, """
                        CREATE TABLE IF NOT EXISTS click_logs (
                            id SERIAL PRIMARY KEY,
                            query TEXT NOT NULL,
                            url TEXT NOT NULL,
                            region TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                        CREATE TABLE IF NOT EXISTS api_keys (
                            id SERIAL PRIMARY KEY,
                            key TEXT UNIQUE NOT NULL,
                            name TEXT,
                            is_active BOOLEAN DEFAULT TRUE,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            last_used_at TIMESTAMP
                        );
                        CREATE INDEX IF NOT EXISTS idx_click_logs_query ON click_logs(query);
                        CREATE TABLE IF NOT EXISTS api_analytics (
                            id SERIAL PRIMARY KEY,
                            endpoint TEXT NOT NULL,
                            target_url TEXT,
                            r_src TEXT,
                            r_ua TEXT,
                            r_cli TEXT,
                            r_sv TEXT,
                            r_csrf TEXT,
                            r_ei TEXT,
                            r_sig TEXT,
                            r_vid TEXT,
                            r_oq TEXT,
                            r_lp TEXT,
                            ip_address TEXT,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                        CREATE INDEX IF NOT EXISTS idx_api_analytics_r_src ON api_analytics(r_src);
                        CREATE INDEX IF NOT EXISTS idx_api_analytics_created ON api_analytics(created_at);
                        CREATE INDEX IF NOT EXISTS idx_api_keys_key ON api_keys(key);
                        CREATE TABLE IF NOT EXISTS ai_reports (
                            url TEXT PRIMARY KEY,
                            report_count INT DEFAULT 1
                        );
                        CREATE TABLE IF NOT EXISTS pages (
                            id SERIAL PRIMARY KEY,
                            url TEXT UNIQUE NOT NULL,
                            title TEXT,
                            description TEXT,
                            content TEXT,
                            content_hash TEXT,
                            http_status INT,
                            price REAL,
                            favicon_url TEXT,
                            main_color TEXT,
                            other_engine TEXT,
                            crawled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                        );
                        ALTER TABLE pages ADD COLUMN IF NOT EXISTS other_engine TEXT;
                        ALTER TABLE pages ADD COLUMN IF NOT EXISTS favicon_url TEXT;
                        ALTER TABLE pages ADD COLUMN IF NOT EXISTS main_color TEXT;
                    """)
                    print("[DB DEBUG] CREATE TABLE execution finished successfully.", flush=True)
            except Exception as e:
                print(f"[DB DEBUG] FATAL ERROR in init_pool: {e}", flush=True)
                import traceback
                traceback.print_exc()
                raise
        else:
            print("[DB DEBUG] Skipping initialization because _pool is already set.", flush=True)

    @classmethod
    async def get_pool(cls):
        if cls._pool is None:
            await cls.init_pool() # Fallback for non-FastAPI scripts (crawler, tests)
        return cls._pool

    @classmethod
    async def close_pool(cls):
        if cls._pool:
            await cls._pool.close()
            cls._pool = None

async def run_ddl(conn, sql: str):
    """Run schema statements with a cluster-wide lock.

    CREATE ... IF NOT EXISTS is not safe when several workers start at the
    same moment (both pass the check, one fails on the catalog). The advisory
    lock makes them take turns.
    """
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(7314001)")
        await conn.execute(sql)


@asynccontextmanager
async def get_db_connection():
    pool = await Database.get_pool()
    async with pool.acquire() as connection:
        yield connection
