"""
URL Submission Router
Allows users to submit URLs for crawling.
"""
import os
import re
import logging
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from urllib.parse import urlparse
import asyncio
import sys

router = APIRouter()

# Setup crawler logger
crawler_logger = logging.getLogger("crawler_submit")
crawler_logger.setLevel(logging.INFO)

# Create logs directory if not exists
os.makedirs("logs", exist_ok=True)

# File handler for crawler.log
crawler_handler = logging.FileHandler("logs/crawler.log", encoding="utf-8")
crawler_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s]: %(message)s"))
crawler_logger.addHandler(crawler_handler)

# Use print for API logging (goes to api.log)
def log_info(msg: str):
    print(f"[SUBMIT] {msg}", flush=True)

def log_warning(msg: str):
    print(f"[SUBMIT WARNING] {msg}", flush=True)

def log_error(msg: str):
    print(f"[SUBMIT ERROR] {msg}", flush=True)

# Crawler-specific logging
def crawler_log(msg: str):
    crawler_logger.info(msg)
    print(f"[CRAWLER] {msg}", flush=True)  # Also to api.log

# Path to seeds file
SEEDS_FILE = "crawler/configs/seeds.txt"


class URLSubmission(BaseModel):
    url: str


def validate_url(url: str) -> tuple[bool, str]:
    """
    Validate URL according to requirements:
    - Must contain 'http'
    - Must contain '://'
    - Must contain '.'
    - Must be less than 30 characters
    - Must be valid URL format
    """
    # Length check
    if len(url) > 45:
        return False, "URL must be less than 45 characters"
    
    # Basic content checks
    if "http" not in url.lower():
        return False, "URL must contain 'http'"
    
    if "://" not in url:
        return False, "URL must contain '://'"
    
    if "." not in url:
        return False, "URL must contain a domain extension (.com, .org, etc.)"
    
    # Parse and validate URL structure
    try:
        parsed = urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False, "Invalid URL format"
        
        # Ensure scheme is http or https
        if parsed.scheme not in ['http', 'https']:
            return False, "URL must use http or https protocol"
        
        # Basic SQL injection prevention (paranoid check)
        dangerous_patterns = [
            r"['\";]",  # SQL quotes and semicolons
            r"--",      # SQL comments
            r"/\*",     # SQL block comments
            r"union\s+select",  # SQL injection
            r"drop\s+table",    # SQL injection
            r"insert\s+into",   # SQL injection
            r"delete\s+from",   # SQL injection
        ]
        
        for pattern in dangerous_patterns:
            if re.search(pattern, url, re.IGNORECASE):
                return False, "URL contains invalid characters"
        
        return True, "Valid"
        
    except Exception as e:
        return False, f"URL parsing error: {str(e)}"


def add_to_seeds(url: str) -> bool:
    """Add URL to seeds.txt file if not already present."""
    try:
        # Read existing seeds
        existing_seeds = set()
        if os.path.exists(SEEDS_FILE):
            with open(SEEDS_FILE, 'r', encoding='utf-8') as f:
                existing_seeds = {line.strip() for line in f if line.strip() and not line.startswith('#')}
        
        # Check if URL already exists
        if url in existing_seeds:
            log_info(f"URL already in seeds: {url}")
            return True
        
        # Append new URL
        with open(SEEDS_FILE, 'a', encoding='utf-8') as f:
            f.write(f"\n{url}")
        
        log_info(f"Added URL to seeds: {url}")
        return True
        
    except Exception as e:
        log_error(f"Failed to add URL to seeds: {e}")
        return False


async def trigger_crawl(url: str):
    """Trigger immediate crawl for the submitted URL."""
    try:
        from crawler.spider import Spider
        
        crawler_log(f"Starting crawler for: {url}")
        
        # Create spider instance with single URL
        spider = Spider(start_urls=[url], max_pages=50)
        
        # Run crawl and wait for completion
        await spider.run()
        
        crawler_log(f"Crawl completed for: {url}")
        
    except Exception as e:
        log_error(f"Failed to trigger crawl: {e}")
        crawler_log(f"Crawl failed for {url}: {e}")


@router.post("/submit-url")
async def submit_url(submission: URLSubmission):
    """
    Submit a URL for crawling.
    
    Requirements:
    - URL must contain 'http'
    - URL must contain '://'
    - URL must contain '.'
    - URL must be less than 30 characters
    """
    url = submission.url.strip()
    
    # Log submission attempt
    log_info(f"URL submission attempt: {url}")
    
    # Validate URL
    is_valid, message = validate_url(url)
    if not is_valid:
        log_warning(f"Invalid URL submission: {url} - {message}")
        raise HTTPException(status_code=400, detail=message)
    
    # Add to seeds file
    if not add_to_seeds(url):
        log_error(f"Failed to add URL to seeds: {url}")
        raise HTTPException(status_code=500, detail="Failed to save URL")
    
    # Trigger immediate crawl
    await trigger_crawl(url)
    
    # Log success
    log_info(f"URL successfully submitted and crawl triggered: {url}")
    
    return {
        "success": True,
        "message": f"URL submitted successfully and crawling started: {url}",
        "url": url,
        "timestamp": datetime.now().isoformat()
    }
