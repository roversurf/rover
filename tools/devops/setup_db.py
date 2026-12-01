#!/usr/bin/env python3
import os
import sys
import json
import subprocess
import time
from urllib.parse import unquote, urlparse

from dotenv import load_dotenv
from elasticsearch import Elasticsearch, helpers

load_dotenv()

# Configuration
DB_NAME = "rover_db"
DB_USER = "rover_user"
# The password comes from DATABASE_URL in .env, never from the code.
DB_PASS = unquote(urlparse(os.getenv("DATABASE_URL", "")).password or "")
ES_URL = os.getenv("ELASTICSEARCH_URL", "https://127.0.0.1:9200")
ES_USER = os.getenv("ES_USER", "elastic")
ES_PASSWORD = os.getenv("ES_PASSWORD")
INDEX_NAME = "pages"

BACKUP_DIR = "db"
PG_BACKUP = os.path.join(BACKUP_DIR, "postgres_backup.dump")
ES_BACKUP = os.path.join(BACKUP_DIR, "elasticsearch_backup.jsonl")

def run_cmd(cmd, shell=False, env=None):
    cmd_str = cmd if isinstance(cmd, str) else ' '.join(cmd)
    print(f"Executing: {cmd_str}")
    try:
        process = subprocess.Popen(
            cmd, shell=shell, env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        for line in process.stdout:
            print(line, end='', flush=True)
        
        process.wait()
        if process.returncode != 0:
            print(f"Error: Command failed with exit code {process.returncode}")
            return False
    except Exception as e:
        print(f"Error: {e}")
        return False
    return True

def restore_postgres():
    print("----------------------------------------")
    print("  Restoring PostgreSQL Database")
    print("----------------------------------------")
    if not os.path.exists(PG_BACKUP):
        print(f"PostgreSQL backup not found: {PG_BACKUP}")
        return False

    env = os.environ.copy()
    env["PGPASSWORD"] = DB_PASS
    
    # Create database if missing
    subprocess.run(["createdb", "-U", "postgres", DB_NAME], env=env, stderr=subprocess.DEVNULL)
    
    # Connect as superuser to grant permissions
    subprocess.run(["psql", "-U", "postgres", "-d", DB_NAME, "-c", f"GRANT ALL ON SCHEMA public TO {DB_USER}; GRANT ALL ON SCHEMA public TO postgres;"], env=env)
    
    cmd = [
        "pg_restore",
        "-v",
        "-U", "postgres",
        "-d", DB_NAME,
        "--no-owner",
        PG_BACKUP
    ]
    return run_cmd(cmd, env=env)

def restore_elasticsearch():
    print("----------------------------------------")
    print("  Restoring Elasticsearch Index")
    print("----------------------------------------")
    if not os.path.exists(ES_BACKUP):
        print(f"Elasticsearch backup not found: {ES_BACKUP}")
        return False

    es = Elasticsearch(ES_URL)
    if not es.ping():
        print(f"Could not connect to Elasticsearch at {ES_URL}")
        return False

    if not es.indices.exists(index=INDEX_NAME):
        es.indices.create(index=INDEX_NAME)

    def actions():
        with open(ES_BACKUP, 'r', encoding='utf-8') as f:
            for line in f:
                doc = json.loads(line)
                yield {
                    "_index": INDEX_NAME,
                    "_id": doc["_id"],
                    "_source": doc["_source"]
                }

    print("Restoring documents to index...")
    success, failed = helpers.bulk(es, actions(), chunk_size=500)
    print(f"Successfully restored {success} documents. Failures: {len(failed) if isinstance(failed, list) else failed}")
    return True

def main():
    if not os.path.isdir(BACKUP_DIR):
        print(f"Backup directory '{BACKUP_DIR}' not found.")
        sys.exit(1)

    programs = ["pg_restore", "psql", "createdb"]
    for prog in programs:
        if subprocess.run(["which", prog], capture_output=True).returncode != 0:
            print(f"Warning: '{prog}' not found in PATH.")

    if restore_postgres() and restore_elasticsearch():
        print("\n----------------------------------------")
        print("  Database Restoration Successful")
        print("----------------------------------------")
        print("System is ready for local deployment.")
    else:
        print("\nRestoration process encountered issues. Check logs above.")

if __name__ == "__main__":
    main()
