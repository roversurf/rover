import asyncio
import os
import sys
from elasticsearch import Elasticsearch, helpers
import asyncpg
from dotenv import load_dotenv
from urllib.parse import urlparse

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
ES_URL = os.getenv("ELASTICSEARCH_URL", "https://127.0.0.1:9200")
INDEX_NAME = "pages"

async def sync_pg_to_es():
    print(f"Connecting to Postgres: {DATABASE_URL}")
    print(f"Connecting to Elasticsearch: {ES_URL}")
    
    ES_USER = os.getenv("ES_USER", "elastic")
    ES_PASSWORD = os.getenv("ES_PASSWORD")
    
    import warnings
    warnings.filterwarnings("ignore")
    
    es = Elasticsearch(
        [ES_URL],
        basic_auth=(ES_USER, ES_PASSWORD),
        verify_certs=False,
        ssl_show_warn=False,
        request_timeout=30,
        headers={"Accept": "application/vnd.elasticsearch+json; compatible-with=8"}
    )
    if not es.ping():
        print(f"Error: Could not connect to Elasticsearch at {ES_URL}")
        return

    conn = await asyncpg.connect(DATABASE_URL)
    
    # Get total count
    total = await conn.fetchval("SELECT COUNT(*) FROM pages")
    print(f"Total pages in Postgres: {total}")
    
    if not es.indices.exists(index=INDEX_NAME):
        print(f"Creating index: {INDEX_NAME}")
        es.indices.create(index=INDEX_NAME)

    print("Starting synchronization...")
    
    batch_size = 1000
    offset = 0
    synced = 0

    while True:
        rows = await conn.fetch(
            "SELECT id, url, title, description, content, crawled_at, price, http_status FROM pages ORDER BY id LIMIT $1 OFFSET $2",
            batch_size, offset
        )
        
        if not rows:
            break
            
        actions = []
        for row in rows:
            domain = urlparse(row['url']).netloc.replace("www.", "")
            actions.append({
                "_index": INDEX_NAME,
                "_id": str(row['id']),
                "_source": {
                    "url": row['url'],
                    "title": row['title'],
                    "description": row['description'],
                    "content": row['content'],
                    "crawled_at": row['crawled_at'].isoformat() if row['crawled_at'] else None,
                    "price": row['price'],
                    "domain": domain,
                    "http_status": row.get('http_status', 200)
                }
            })
            
        try:
            success, errors = helpers.bulk(es, actions, raise_on_error=False, chunk_size=50, max_chunk_bytes=10*1024*1024)
            if errors:
                print(f"  Warning: {len(errors)} documents had issues in batch.")
            synced += success
        except Exception as bulk_err:
            print(f"  Batch failed ({bulk_err}), retrying one by one...")
            for action in actions:
                try:
                    helpers.bulk(es, [action], raise_on_error=False)
                    synced += 1
                except Exception:
                    # Truncate content to 500KB and retry
                    doc_id = action["_id"]
                    content = action["_source"].get("content", "")
                    if content and len(content) > 500000:
                        action["_source"]["content"] = content[:500000]
                        print(f"  Truncated doc {doc_id} ({len(content)} -> 500000 chars)")
                    try:
                        helpers.bulk(es, [action], raise_on_error=False)
                        synced += 1
                    except Exception as final_err:
                        print(f"  FAILED doc {doc_id}: {final_err}")
        
        offset += batch_size
        print(f"Progress: {synced}/{total} synchronized...")

    await conn.close()
    print("\n----------------------------------------")
    print(f"  Synchronization Complete! {synced} docs")
    print("----------------------------------------")

if __name__ == "__main__":
    asyncio.run(sync_pg_to_es())
