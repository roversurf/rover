#!/usr/bin/env python3
import os
import sys
import json
import subprocess
from datetime import datetime
import warnings
from elasticsearch import Elasticsearch, helpers
from dotenv import load_dotenv

# Filter out SSL warnings since we are connecting to a local non-SSL instance
warnings.filterwarnings("ignore")

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

load_dotenv()

# Configuration
BACKUP_DIR = "db"
PG_BACKUP = os.path.join(BACKUP_DIR, "postgres_backup.dump")
ES_BACKUP = os.path.join(BACKUP_DIR, "elasticsearch_backup.jsonl")

# Get connection details from .env
DATABASE_URL = os.getenv("DATABASE_URL")
ES_URL = os.getenv("ELASTICSEARCH_URL", "http://127.0.0.1:9200")
INDEX_NAME = "pages"

def run_cmd(cmd, env=None):
    cmd_str = ' '.join(cmd) if isinstance(cmd, list) else cmd
    print(f"Executing: {cmd_str}")
    try:
        # Use Popen to stream output in real-time
        process = subprocess.Popen(
            cmd, 
            env=env, 
            stdout=subprocess.PIPE, 
            stderr=subprocess.STDOUT, 
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        # Read and print output line by line
        if process.stdout:
            for line in process.stdout:
                print(f"  [PG] {line.strip()}")
            
        process.wait()
        
        if process.returncode != 0:
            print(f"Error: Command failed with exit code {process.returncode}")
            return False
        return True
    except Exception as e:
        print(f"Error executing command: {e}")
        return False

def backup_postgres():
    print("\n----------------------------------------")
    print("  Backing up PostgreSQL Database")
    print("----------------------------------------")
    
    if not DATABASE_URL:
        print("Error: DATABASE_URL not found in .env")
        return False

    # Added -v for verbose output to see progress
    cmd = [
        "pg_dump",
        "-v",
        "--dbname=" + DATABASE_URL,
        "--format=custom",
        "--file=" + PG_BACKUP,
        "--no-owner",
        "--no-acl"
    ]
    
    return run_cmd(cmd)

import traceback

def backup_elasticsearch():
    print("\n----------------------------------------")
    print("  Backing up Elasticsearch Index")
    print("----------------------------------------")
    
    # Debug: Print the URL being used
    print(f"  Debug: Attempting to connect to '{ES_URL}'")
    
    try:
        # Configure client for ES 8.x compatibility with plain HTTP (security disabled)
        # Added headers to force compatibility with version 8, since library is 9.x
        es = Elasticsearch(
            [ES_URL],
            verify_certs=False,
            ssl_show_warn=False,
            request_timeout=30,
            headers={"Accept": "application/vnd.elasticsearch+json; compatible-with=8"}
        )
        
        # More detailed check before ping
        print("  Debug: Sending ping...")
        if not es.ping():
            print(f"  Error: es.ping() returned False for {ES_URL}")
            # Try to get more info by doing a basic info() call
            try:
                info = es.info()
                print(f"  Debug: es.info() success: {info.get('name')}")
            except Exception as inner_e:
                print(f"  Debug: es.info() also failed: {inner_e}")
            
            return False
        
        print("  Debug: Connection successful!")
    except Exception as e:
        print(f"  Critical Error: Could not initialize Elasticsearch client: {e}")
        traceback.print_exc()
        return False

    if not es.indices.exists(index=INDEX_NAME):
        print(f"Index '{INDEX_NAME}' does not exist. Nothing to backup.")
        return True

    print(f"Exporting index '{INDEX_NAME}' to {ES_BACKUP}...")
    
    try:
        count = 0
        with open(ES_BACKUP, 'w', encoding='utf-8') as f:
            # Use scan helper for large result sets
            for hit in helpers.scan(es, index=INDEX_NAME, query={"query": {"match_all": {}}}):
                f.write(json.dumps(hit) + "\n")
                count += 1
                if count % 1000 == 0:
                    print(f"  Processed {count} documents...")
        
        print(f"Successfully backed up {count} documents.")
        return True
    except Exception as e:
        print(f"Error during Elasticsearch backup: {e}")
        traceback.print_exc()
        return False

def main():
    if not os.path.isdir(BACKUP_DIR):
        print(f"Creating backup directory '{BACKUP_DIR}'...")
        os.makedirs(BACKUP_DIR, exist_ok=True)

    pg_success = backup_postgres()
    es_success = backup_elasticsearch()

    if pg_success and es_success:
        print("\n----------------------------------------")
        print("  Backup Process Completed Successfully")
        print("----------------------------------------")
        print(f"Postgres backup: {PG_BACKUP}")
        print(f"Elasticsearch backup: {ES_BACKUP}")
    else:
        print("\nBackup process encountered issues. Check logs above.")
        sys.exit(1)

if __name__ == "__main__":
    main()
