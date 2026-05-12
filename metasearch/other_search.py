#!/usr/bin/env python3
import sys
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote
from typing import Dict, Optional
import urllib3
import time
import random
urllib3.disable_warnings()
try:
    from lib.search_logger import slog
except ImportError:
    def slog(msg): pass


class HeaderManager:
    def __init__(self):
        self.user_agents = [
            # Chrome Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            
            # Chrome macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            
            # Firefox Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            
            # Firefox macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
            
            # Safari macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
        ]
        
        self.accept_languages = [
            'en-US,en;q=0.9',
            'en-GB,en;q=0.9',
            'tr-TR,tr;q=0.9,en;q=0.8',
        ]
    
    def get_random_headers(self) -> Dict[str, str]:
        return {
            'User-Agent': random.choice(self.user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': random.choice(self.accept_languages),
            'Accept-Encoding': 'gzip, deflate, br',
            'Cache-Control': random.choice(['no-cache', 'max-age=0']),
            'Pragma': 'no-cache',
            'DNT': '1',
        }


class RedditParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def search(self, query: str) -> Optional[Dict]:
        start_time = time.time()
        headers = self.header_manager.get_random_headers()
        slog(f"      [REDDIT] search_start query=\"{query}\"")
        
        try:
            # Try old Reddit first
            url = f'https://old.reddit.com/search?q={quote(query)}&sort=relevance&t=all'
            slog(f"      [REDDIT] fetch_start url={url[:80]}")
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False)
            fetch_elapsed = time.time() - start_time
            slog(f"      [REDDIT] fetch_end status={response.status_code} elapsed={fetch_elapsed:.3f}s bytes={len(response.content)}")
            response.raise_for_status()
            
            slog(f"      [REDDIT] parse_start html_chars={len(response.text)}")
            soup = BeautifulSoup(response.text, 'lxml')
            
            # Find first search result in old Reddit
            result_elem = soup.find('div', {'class': 'search-result-link'})
            if not result_elem:
                result_elem = soup.find('div', {'class': 'thing'})
            
            if result_elem:
                slog(f"      [REDDIT] result_elem_found")
                # Extract title
                title_elem = result_elem.find('a', {'class': 'search-title'})
                if not title_elem:
                    title_elem = result_elem.find('a', {'data-event-action': 'title'})
                if not title_elem:
                    title_elem = result_elem.find('a', class_=lambda x: x and 'title' in str(x))
                
                if title_elem:
                    title = title_elem.get_text(strip=True)
                    url = title_elem.get('href', '')
                    
                    if url.startswith('/r/'):
                        url = 'https://www.reddit.com' + url
                    elif not url.startswith('http'):
                        url = 'https://www.reddit.com' + url
                    
                    end_time = time.time()
                    elapsed = end_time - start_time
                    slog(f"      [REDDIT] search_end FOUND elapsed={elapsed:.3f}s title=\"{title[:50]}\" url={url[:60]}")
                    print(f"Reddit search completed in {elapsed:.2f} seconds", file=sys.stderr)
                    
                    return {
                        'title': title,
                        'url': url,
                        'snippet': '',
                        'source': 'reddit'
                    }
                else:
                    slog(f"      [REDDIT] no_title_elem_found")
            else:
                slog(f"      [REDDIT] no_result_elem_found")
            
            end_time = time.time()
            elapsed = end_time - start_time
            slog(f"      [REDDIT] search_end NO_RESULTS elapsed={elapsed:.3f}s")
            print(f"Reddit search completed in {elapsed:.2f} seconds (no results)", file=sys.stderr)
            return None
            
        except Exception as e:
            end_time = time.time()
            elapsed = end_time - start_time
            slog(f"      [REDDIT] search_end FAILED elapsed={elapsed:.3f}s error={type(e).__name__}: {e}")
            print(f"Reddit search failed in {elapsed:.2f} seconds", file=sys.stderr)
            return None


class MojeekParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def search(self, query: str) -> Optional[Dict]:
        start_time = time.time()
        headers = self.header_manager.get_random_headers()
        slog(f"      [MOJEEK] search_start query=\"{query}\"")
        
        try:
            url = f'https://www.mojeek.com/search?q={quote(query)}&theme=dark'
            slog(f"      [MOJEEK] fetch_start url={url[:80]}")
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False)
            fetch_elapsed = time.time() - start_time
            slog(f"      [MOJEEK] fetch_end status={response.status_code} elapsed={fetch_elapsed:.3f}s bytes={len(response.content)}")
            response.raise_for_status()
            
            slog(f"      [MOJEEK] parse_start html_chars={len(response.text)}")
            soup = BeautifulSoup(response.text, 'lxml')
            
            # Find first search result
            result_elem = soup.select_one('ul.results-standard li')
            
            if result_elem:
                slog(f"      [MOJEEK] result_elem_found")
                # Extract title
                title_elem = result_elem.select_one('h2 a.title')
                if title_elem:
                    title = title_elem.get_text(strip=True)
                    url = title_elem.get('href', '')
                    
                    # Get snippet
                    snippet = ''
                    snippet_elem = result_elem.select_one('p.s')
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                    
                    end_time = time.time()
                    elapsed = end_time - start_time
                    slog(f"      [MOJEEK] search_end FOUND elapsed={elapsed:.3f}s title=\"{title[:50]}\" url={url[:60]}")
                    print(f"Mojeek search completed in {elapsed:.2f} seconds", file=sys.stderr)
                    
                    return {
                        'title': title,
                        'url': url,
                        'snippet': snippet,
                        'source': 'mojeek'
                    }
                else:
                    slog(f"      [MOJEEK] no_title_elem_found")
            else:
                slog(f"      [MOJEEK] no_result_elem_found")
            
            end_time = time.time()
            elapsed = end_time - start_time
            slog(f"      [MOJEEK] search_end NO_RESULTS elapsed={elapsed:.3f}s")
            print(f"Mojeek search completed in {elapsed:.2f} seconds (no results)", file=sys.stderr)
            return None
            
        except Exception as e:
            end_time = time.time()
            elapsed = end_time - start_time
            slog(f"      [MOJEEK] search_end FAILED elapsed={elapsed:.3f}s error={type(e).__name__}: {e}")
            print(f"Mojeek search failed in {elapsed:.2f} seconds", file=sys.stderr)
            return None


def get_reddit_result(query: str) -> Optional[Dict]:
    """Get single Reddit result for query"""
    slog(f"    [REDDIT_WRAPPER] start query=\"{query}\"")
    parser = RedditParser()
    result = parser.search(query)
    slog(f"    [REDDIT_WRAPPER] end result={'found' if result else 'none'}")
    return result


def get_mojeek_result(query: str) -> Optional[Dict]:
    """Get single Mojeek result for query"""
    slog(f"    [MOJEEK_WRAPPER] start query=\"{query}\"")
    parser = MojeekParser()
    result = parser.search(query)
    slog(f"    [MOJEEK_WRAPPER] end result={'found' if result else 'none'}")
    return result


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        query = ' '.join(sys.argv[1:])
        reddit_result = get_reddit_result(query)
        mojeek_result = get_mojeek_result(query)
        
        if reddit_result:
            print(f"[1] [REDDIT] {reddit_result['title']}")
            print(f"    {reddit_result['url']}")
        else:
            print("No Reddit result found.")
        
        if mojeek_result:
            print(f"[2] [MOJEEK] {mojeek_result['title']}")
            print(f"    {mojeek_result['url']}")
            if mojeek_result['snippet']:
                print(f"    {mojeek_result['snippet'][:150]}...")
        else:
            print("No Mojeek result found.")