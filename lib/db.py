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
                
                cls._pool = await asyncpg.create_pool(
                    DATABASE_URL,
                    min_size=50,
                    max_size=300,
                    command_timeout=60
                )
                print("[DB DEBUG] Pool created successfully. Acquiring connection for table check...", flush=True)
                
                async with cls._pool.acquire() as conn:
                    print("[DB DEBUG] Connection acquired. Executing CREATE TABLE for click_logs...", flush=True)
                    await conn.execute("""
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

@asynccontextmanager
async def get_db_connection():
    pool = await Database.get_pool()
    async with pool.acquire() as connection:
        yield connection
