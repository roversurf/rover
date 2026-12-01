#!/usr/bin/env python3
import sys
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote
from typing import Dict, Optional
import urllib3
import time
import random


def _txt(elem) -> str:
    """The element's text with its own spacing. get_text(strip=True) strips every
    piece separately, so a highlighted word lost its spaces: "by <b>Ilber</b> Ortaylı"
    became "byIlberOrtaylı"."""
    return re.sub(r"\s+", " ", elem.get_text()).strip()

urllib3.disable_warnings()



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
        
        try:
            # Try old Reddit first
            url = f'https://old.reddit.com/search?q={quote(query)}&sort=relevance&t=all'
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False)
            fetch_elapsed = time.time() - start_time
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'lxml')
            
            # Find first search result in old Reddit
            result_elem = soup.find('div', {'class': 'search-result-link'})
            if not result_elem:
                result_elem = soup.find('div', {'class': 'thing'})
            
            if result_elem:
                # Extract title
                title_elem = result_elem.find('a', {'class': 'search-title'})
                if not title_elem:
                    title_elem = result_elem.find('a', {'data-event-action': 'title'})
                if not title_elem:
                    title_elem = result_elem.find('a', class_=lambda x: x and 'title' in str(x))
                
                if title_elem:
                    title = _txt(title_elem)
                    url = title_elem.get('href', '')
                    
                    if url.startswith('/r/'):
                        url = 'https://www.reddit.com' + url
                    elif not url.startswith('http'):
                        url = 'https://www.reddit.com' + url
                    
                    end_time = time.time()
                    elapsed = end_time - start_time
                    print(f"Reddit search completed in {elapsed:.2f} seconds", file=sys.stderr)
                    
                    return {
                        'title': title,
                        'url': url,
                        'snippet': '',
                        'source': 'reddit'
                    }
                else:
                    pass
            else:
                pass
            
            end_time = time.time()
            elapsed = end_time - start_time
            print(f"Reddit search completed in {elapsed:.2f} seconds (no results)", file=sys.stderr)
            return None
            
        except Exception as e:
            end_time = time.time()
            elapsed = end_time - start_time
            print(f"Reddit search failed in {elapsed:.2f} seconds", file=sys.stderr)
            return None


class MojeekParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def search(self, query: str) -> Optional[Dict]:
        start_time = time.time()
        headers = self.header_manager.get_random_headers()
        
        try:
            url = f'https://www.mojeek.com/search?q={quote(query)}&theme=dark'
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False)
            fetch_elapsed = time.time() - start_time
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'lxml')
            
            # Find first search result
            result_elem = soup.select_one('ul.results-standard li')
            
            if result_elem:
                # Extract title
                title_elem = result_elem.select_one('h2 a.title')
                if title_elem:
                    title = _txt(title_elem)
                    url = title_elem.get('href', '')
                    
                    # Get snippet
                    snippet = ''
                    snippet_elem = result_elem.select_one('p.s')
                    if snippet_elem:
                        snippet = _txt(snippet_elem)
                    
                    end_time = time.time()
                    elapsed = end_time - start_time
                    print(f"Mojeek search completed in {elapsed:.2f} seconds", file=sys.stderr)
                    
                    return {
                        'title': title,
                        'url': url,
                        'snippet': snippet,
                        'source': 'mojeek'
                    }
                else:
                    pass
            else:
                pass
            
            end_time = time.time()
            elapsed = end_time - start_time
            print(f"Mojeek search completed in {elapsed:.2f} seconds (no results)", file=sys.stderr)
            return None
            
        except Exception as e:
            end_time = time.time()
            elapsed = end_time - start_time
            print(f"Mojeek search failed in {elapsed:.2f} seconds", file=sys.stderr)
            return None


def get_reddit_result(query: str) -> Optional[Dict]:
    """Get single Reddit result for query"""
    parser = RedditParser()
    result = parser.search(query)
    return result


def get_mojeek_result(query: str) -> Optional[Dict]:
    """Get single Mojeek result for query"""
    parser = MojeekParser()
    result = parser.search(query)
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