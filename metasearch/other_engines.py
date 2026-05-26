#!/usr/bin/env python3
import sys
import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, urlparse, parse_qs
from typing import List, Dict, Optional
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
        self.current_region = "global"
        self.user_agents = [
            # Chrome Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36',
            
            # Chrome macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_14_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            
            # Chrome Linux
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Ubuntu; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            
            # Firefox Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:119.0) Gecko/20100101 Firefox/119.0',
            
            # Firefox macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:120.0) Gecko/20100101 Firefox/120.0',
            
            # Firefox Linux
            'Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0',
            
            # Safari macOS
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_14_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Safari/605.1.15',
            
            # Edge Windows
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0',
            
            # Mobile Chrome
            'Mozilla/5.0 (Linux; Android 10; SM-G973F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
            'Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/120.0.0.0 Mobile/15E148 Safari/604.1',
        ]
        
        self.accept_languages = [
            'en-US,en;q=0.9',
            'en-GB,en;q=0.9',
            'tr-TR,tr;q=0.9,en;q=0.8',
        ]
        
        self.accept_encodings = [
            'gzip, deflate, br',
            'gzip, deflate, br, zstd',
            'gzip, deflate',
            'br, gzip, deflate',
        ]
        
        self.sec_ch_ua_platforms = [
            '"Windows"',
            '"macOS"',
            '"Linux"',
        ]
        
        self.sec_ch_ua_browsers = [
            '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            '"Not_A Brand";v="8", "Chromium";v="119", "Google Chrome";v="119"',
            '"Not A(Brand";v="99", "Google Chrome";v="121", "Chromium";v="121"',
            '"Microsoft Edge";v="119", "Chromium";v="119", "Not?A_Brand";v="24"',
        ]
    
    def get_random_headers(self, engine_type: str = 'general') -> Dict[str, str]:
        """Generate randomized headers for different engines"""
        if self.current_region == "global" or not self.current_region:
            accept_lang = random.choice(self.accept_languages)
        else:
            reg = self.current_region
            accept_lang = f'{reg.lower()}-{reg.upper()},{reg.lower()};q=0.9,en;q=0.8'

        base_headers = {
            'User-Agent': random.choice(self.user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Language': accept_lang,
            'Accept-Encoding': random.choice(self.accept_encodings),
            'Cache-Control': random.choice(['no-cache', 'max-age=0', 'no-store']),
            'Pragma': 'no-cache',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': random.choice(['none', 'same-origin', 'cross-site']),
            'Sec-Fetch-User': '?1',
            'DNT': random.choice(['1', '0']),
        }
        
        # Add Chrome-specific headers for Chrome user agents
        if 'Chrome' in base_headers['User-Agent'] and 'Edg' not in base_headers['User-Agent']:
            base_headers.update({
                'sec-ch-ua': random.choice(self.sec_ch_ua_browsers),
                'sec-ch-ua-mobile': '?0',
                'sec-ch-ua-platform': random.choice(self.sec_ch_ua_platforms),
            })
        
        # Engine-specific customizations
        if engine_type == 'bing':
            base_headers.update({
                'Cookie': 'SRCHHPGUSR=SRCHLANG=tr',
                'Referer': 'https://www.bing.com/',
            })
        elif engine_type == 'ddg':
            base_headers.update({
                'Referer': 'https://duckduckgo.com/',
            })
        elif engine_type == 'ask':
            base_headers.update({
                'Referer': 'https://www.ask.com/',
            })
        elif engine_type == 'startpage':
            base_headers.update({
                'Referer': 'https://www.startpage.com/',
            })
        elif engine_type == 'vuhuv':
            base_headers.update({
                'Referer': 'https://vuhuv.com/',
                'Accept-Language': 'tr-TR,tr;q=0.9,en;q=0.8',
            })
        elif engine_type == 'yahoo':
            base_headers.update({
                'Referer': 'https://www.yahoo.com/',
            })
        elif engine_type == 'brave':
            base_headers.update({
                'Referer': 'https://search.brave.com/',
            })
        elif engine_type == 'ecosia':
            base_headers.update({
                'Referer': 'https://www.ecosia.org/',
            })
        
        return base_headers


class BingParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('bing')
        
        if debug:
            print(f"[DEBUG] Bing Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
            print(f"[DEBUG] Bing Accept-Language: {headers['Accept-Language']}", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True, stream=False)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Bing HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Bing Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Bing Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Bing Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Bing parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try multiple selectors for Bing results
        selectors = [
            'li.b_algo',
            'li[class*="algo"]',
            '.b_algo',
            '[class*="b_algo"]',
            'li.b_ans',
            '.sr_scope',
        ]
        
        items = []
        for selector in selectors:
            items = soup.select(selector)
            if items:
                if debug:
                    print(f"[DEBUG] Bing found {len(items)} items with selector: {selector}", file=sys.stderr)
                break
        
        if not items and debug:
            print(f"[DEBUG] Bing no items found with any selector", file=sys.stderr)
            # Debug: show available classes
            all_divs = soup.find_all(['div', 'li'], limit=20)
            classes = set()
            for div in all_divs:
                if div.get('class'):
                    classes.update(div.get('class'))
            print(f"[DEBUG] Bing available classes: {sorted(list(classes))[:10]}", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Try multiple title selectors
                title_elem = None
                title_selectors = ['h2 a', 'h3 a', 'a[href]', '.b_title a', '[class*="title"] a']
                
                for sel in title_selectors:
                    title_elem = item.select_one(sel)
                    if title_elem:
                        break
                
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] Bing item {idx}: no title found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                url = title_elem.get('href', '')
                
                # Handle Bing redirect URLs - extract real URL from tracking link
                if url and 'bing.com/ck/a' in url:
                    try:
                        from urllib.parse import unquote, parse_qs, urlparse
                        import base64
                        
                        # Parse URL and get 'u' parameter
                        parsed = urlparse(url)
                        params = parse_qs(parsed.query)
                        
                        if 'u' in params:
                            encoded_url = params['u'][0]
                            # Remove 'a1' prefix if present
                            if encoded_url.startswith('a1'):
                                encoded_url = encoded_url[2:]
                            
                            # Decode base64
                            try:
                                decoded = base64.b64decode(encoded_url).decode('utf-8')
                                url = decoded
                            except:
                                # If base64 fails, try cite element
                                cite_elem = item.select_one('cite')
                                if cite_elem:
                                    cite_text = cite_elem.get_text(strip=True)
                                    if cite_text:
                                        cite_text = cite_text.split(' › ')[0]
                                        if not cite_text.startswith('http'):
                                            url = 'https://' + cite_text
                                        else:
                                            url = cite_text
                        else:
                            # No 'u' parameter, try cite element
                            cite_elem = item.select_one('cite')
                            if cite_elem:
                                cite_text = cite_elem.get_text(strip=True)
                                if cite_text:
                                    cite_text = cite_text.split(' › ')[0]
                                    if not cite_text.startswith('http'):
                                        url = 'https://' + cite_text
                                    else:
                                        url = cite_text
                    except:
                        # Fallback to cite element
                        cite_elem = item.select_one('cite')
                        if cite_elem:
                            cite_text = cite_elem.get_text(strip=True)
                            if cite_text:
                                cite_text = cite_text.split(' › ')[0]
                                if not cite_text.startswith('http'):
                                    url = 'https://' + cite_text
                                else:
                                    url = cite_text
                
                # Block unwanted domains
                if url:
                    blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'wufazhuce.com', 'app.wufazhuce.com', 'm.wufazhuce.com', 'one.wufazhuce.com', 'asd.pics', 'e3arabi.com', 'zh.hinative.com', 'baidu.com','zhidao.baidu.com', 'answers.microsoft.com', 'bentenmarket.com', 'zybang.com', 'tabelog.com', 'detail.chiebukuro.yahoo.co.jp']
                    if any(blocked in url for blocked in blocked_domains):
                        if debug:
                            print(f"[DEBUG] Bing item {idx}: blocked domain {url}", file=sys.stderr)
                        continue
                
                # Get snippet
                snippet = ''
                snippet_selectors = ['.b_caption p', '.b_snippet', '[class*="caption"] p', 'p']
                for sel in snippet_selectors:
                    snippet_elem = item.select_one(sel)
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                        break
                
                if title and url:
                    results.append({'title': title, 'url': url, 'snippet': snippet, 'source': 'bing'})
                    if debug:
                        print(f"[DEBUG] Bing item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                else:
                    if debug:
                        print(f"[DEBUG] Bing item {idx}: missing title or url", file=sys.stderr)
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Bing item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Bing final results: {len(results)}", file=sys.stderr)
        
        return results


class DuckDuckGoParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('ddg')
        
        if debug:
            print(f"[DEBUG] DDG Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            import subprocess
            
            # Build curl command with random headers
            curl_cmd = [
                'curl', '-s', url,
                '-H', f'User-Agent: {headers["User-Agent"]}',
                '-H', f'Accept: {headers["Accept"]}',
                '-H', f'Accept-Language: {headers["Accept-Language"]}',
                '-H', f'Accept-Encoding: gzip, deflate',  # curl handles compression
                '-H', f'Cache-Control: {headers["Cache-Control"]}',
                '-H', 'Pragma: no-cache',
                '-L', '--compressed'
            ]
            
            start_time = time.time()
            result = subprocess.run(curl_cmd, capture_output=True, timeout=1.5)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] DDG curl: exit_code={result.returncode} in {elapsed:.2f}s, {len(result.stdout)} bytes", file=sys.stderr)
            
            if result.returncode != 0:
                if debug:
                    print(f"[DEBUG] DDG curl error: {result.stderr.decode('utf-8', errors='ignore')[:100]}", file=sys.stderr)
                return None
            
            try:
                return result.stdout.decode('utf-8')
            except UnicodeDecodeError:
                return result.stdout.decode('latin-1', errors='ignore')
                
        except subprocess.TimeoutExpired:
            if debug:
                print(f"[DEBUG] DDG curl timeout after 1.5s", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] DDG curl exception: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] DDG parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try multiple selectors for DDG results
        selectors = [
            'div.result',
            '[data-testid="result"]',
            '.result',
            'article[data-testid="result"]',
            'div[class*="result"]',
            '.web-result',
        ]
        
        items = []
        for selector in selectors:
            items = soup.select(selector)
            if items:
                if debug:
                    print(f"[DEBUG] DDG found {len(items)} items with selector: {selector}", file=sys.stderr)
                break
        
        if not items and debug:
            print(f"[DEBUG] DDG no items found with any selector", file=sys.stderr)
            # Debug: show available classes
            all_divs = soup.find_all(['div', 'article'], limit=20)
            classes = set()
            for div in all_divs:
                if div.get('class'):
                    classes.update(div.get('class'))
            print(f"[DEBUG] DDG available classes: {sorted(list(classes))[:10]}", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Try multiple title selectors
                title_elem = None
                title_selectors = [
                    'a.result__a',
                    '[data-testid="result-title-a"]',
                    'h2 a',
                    'h3 a',
                    'a[href*="duckduckgo.com/l/"]',
                    '.result__title a',
                    'a[class*="result"]'
                ]
                
                for sel in title_selectors:
                    title_elem = item.select_one(sel)
                    if title_elem:
                        break
                
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] DDG item {idx}: no title found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                url = title_elem.get('href', '')
                
                # Handle DDG redirect URLs
                if '//duckduckgo.com/l/?' in url:
                    parsed = urlparse(url)
                    params = parse_qs(parsed.query)
                    if 'uddg' in params:
                        url = params['uddg'][0]
                    else:
                        if debug:
                            print(f"[DEBUG] DDG item {idx}: no uddg param in redirect", file=sys.stderr)
                        continue
                
                # Block unwanted domains
                if url:
                    blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com']
                    if any(blocked in url for blocked in blocked_domains):
                        if debug:
                            print(f"[DEBUG] DDG item {idx}: blocked domain {url}", file=sys.stderr)
                        continue
                
                # Get snippet
                snippet = ''
                snippet_selectors = [
                    'a.result__snippet',
                    '[data-testid="result-snippet"]',
                    '.result__snippet',
                    '.snippet',
                    'span[class*="snippet"]'
                ]
                for sel in snippet_selectors:
                    snippet_elem = item.select_one(sel)
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                        break
                
                if title and url:
                    results.append({'title': title, 'url': url, 'snippet': snippet, 'source': 'duckduckgo'})
                    if debug:
                        print(f"[DEBUG] DDG item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                else:
                    if debug:
                        print(f"[DEBUG] DDG item {idx}: missing title or url", file=sys.stderr)
            except Exception as e:
                if debug:
                    print(f"[DEBUG] DDG item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] DDG final results: {len(results)}", file=sys.stderr)
        
        return results


class AskParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('ask')
        
        if debug:
            print(f"[DEBUG] Ask Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True, stream=False)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Ask HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Ask Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Ask Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Ask Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Ask parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try to parse JSON data from script tag
        json_patterns = [
            'window.MESON.initialState',
            'window.__INITIAL_STATE__',
            'window.MESON',
            '__INITIAL_STATE__'
        ]
        
        for pattern in json_patterns:
            try:
                script_tag = soup.find('script', string=lambda text: text and pattern in text)
                if script_tag:
                    if debug:
                        print(f"[DEBUG] Ask found script with pattern: {pattern}", file=sys.stderr)
                    
                    script_content = script_tag.string
                    
                    if 'window.MESON.initialState' in script_content:
                        start = script_content.find('window.MESON.initialState = ') + len('window.MESON.initialState = ')
                        end = script_content.find('};', start) + 1
                        json_str = script_content[start:end]
                    else:
                        # Try other patterns
                        start_markers = [f'{pattern} = ', f'{pattern}=']
                        for marker in start_markers:
                            if marker in script_content:
                                start = script_content.find(marker) + len(marker)
                                break
                        else:
                            continue
                        
                        end_markers = ['};', '})', '}\n', '};\n']
                        end = len(script_content)
                        for marker in end_markers:
                            pos = script_content.find(marker, start)
                            if pos != -1:
                                end = min(end, pos + len(marker.rstrip('\n;)')))
                        
                        json_str = script_content[start:end]
                    
                    if debug:
                        print(f"[DEBUG] Ask JSON string length: {len(json_str)}", file=sys.stderr)
                    
                    import json
                    data = json.loads(json_str)
                    
                    # Extract search results from different possible paths
                    search_paths = [
                        ['search', 'webResults', 'results'],
                        ['webResults', 'results'],
                        ['results'],
                        ['search', 'results'],
                        ['data', 'results'],
                    ]
                    
                    search_results = None
                    for path in search_paths:
                        current = data
                        try:
                            for key in path:
                                current = current[key]
                            search_results = current
                            if debug:
                                print(f"[DEBUG] Ask found results at path: {' -> '.join(path)}", file=sys.stderr)
                            break
                        except (KeyError, TypeError):
                            continue
                    
                    if not search_results:
                        if debug:
                            print(f"[DEBUG] Ask no results found in JSON, keys: {list(data.keys())}", file=sys.stderr)
                        continue
                    
                    for idx, item in enumerate(search_results[:15], 1):
                        try:
                            title = item.get('title', '')
                            url = item.get('url', '')
                            snippet = item.get('abstract', item.get('description', ''))
                            
                            # Block unwanted domains
                            if url:
                                blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'app.wufazhuce.com', 'm.wufazhuce.com', 'one.wufazhuce.com', 'wufazhuce.com', 'asd.pics', 'questionsanswered.net', 'ask.com']
                                if any(blocked in url for blocked in blocked_domains):
                                    if debug:
                                        print(f"[DEBUG] Ask item {idx}: blocked domain {url}", file=sys.stderr)
                                    continue
                            
                            if title and url:
                                results.append({'title': title, 'url': url, 'snippet': snippet, 'source': 'ask'})
                                if debug:
                                    print(f"[DEBUG] Ask item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                        except Exception as e:
                            if debug:
                                print(f"[DEBUG] Ask item {idx} error: {e}", file=sys.stderr)
                            continue
                    
                    break  # Found results, exit pattern loop
                    
            except json.JSONDecodeError as e:
                if debug:
                    print(f"[DEBUG] Ask JSON decode error for pattern {pattern}: {e}", file=sys.stderr)
                continue
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Ask pattern {pattern} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Ask final results: {len(results)}", file=sys.stderr)
        
        return results


class YahooParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('yahoo')
        
        # Yahoo requires specific headers
        headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        
        if debug:
            print(f"[DEBUG] Yahoo Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Yahoo HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
            
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Yahoo Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Yahoo Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Yahoo Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Yahoo parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try multiple selectors for Yahoo results
        selectors = [
            '#main #web .dd',
            '.algo',
            '#results .algo',
            '#web .dd',
            '.compTitle',
        ]
        
        items = []
        for selector in selectors:
            items = soup.select(selector)
            if items:
                if debug:
                    print(f"[DEBUG] Yahoo found {len(items)} items with selector: {selector}", file=sys.stderr)
                break
        
        if not items and debug:
            print(f"[DEBUG] Yahoo no items found with any selector", file=sys.stderr)
            # Debug: show available classes
            all_divs = soup.find_all(['div', 'li'], limit=20)
            classes = set()
            for div in all_divs:
                if div.get('class'):
                    classes.update(div.get('class'))
            print(f"[DEBUG] Yahoo available classes: {sorted(list(classes))[:10]}", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Try multiple title selectors
                title_elem = None
                title_selectors = [
                    '.compTitle h3 a',
                    '.compTitle a', 
                    'h3 a',
                    'h2 a',
                    '.title a',
                    'a[href]'
                ]
                
                for sel in title_selectors:
                    title_elem = item.select_one(sel)
                    if title_elem:
                        break
                
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] Yahoo item {idx}: no title found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                url = title_elem.get('href', '')
                
                # Handle Yahoo redirect URLs - extract real URL
                if url and 'r.search.yahoo.com' in url:
                    try:
                        from urllib.parse import unquote
                        # Yahoo redirect format: https://r.search.yahoo.com/_ylt=...;_ylu=.../RU=https%3a%2f%2fwww.example.com%2f/RK=2/RS=...
                        if '/RU=' in url:
                            # Extract URL after RU=
                            ru_part = url.split('/RU=')[1].split('/RK=')[0] if '/RK=' in url else url.split('/RU=')[1].split('/RS=')[0]
                            url = unquote(ru_part)
                    except:
                        pass
                
                if not title or not url:
                    if debug:
                        print(f"[DEBUG] Yahoo item {idx}: missing title or url", file=sys.stderr)
                    continue
                
                # Block unwanted domains
                blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'wufazhuce.com', 'app.wufazhuce.com', 'm.wufazhuce.com', 'one.wufazhuce.com', 'asd.pics', 'e3arabi.com', 'ask.com']
                if any(blocked in url for blocked in blocked_domains):
                    if debug:
                        print(f"[DEBUG] Yahoo item {idx}: blocked domain {url}", file=sys.stderr)
                    continue
                
                # Get snippet
                snippet = ''
                snippet_selectors = [
                    '.compText',
                    '.abstract',
                    'p',
                    '.content'
                ]
                for sel in snippet_selectors:
                    snippet_elem = item.select_one(sel)
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                        break
                
                results.append({
                    'title': title,
                    'url': url,
                    'snippet': snippet,
                    'source': 'yahoo'
                })
                
                if debug:
                    print(f"[DEBUG] Yahoo item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                    
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Yahoo item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Yahoo final results: {len(results)}", file=sys.stderr)
        
        return results


class VuhuvParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('vuhuv')
        
        if debug:
            print(f"[DEBUG] Vuhuv Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            # Step 1: Get session cookie from main page
            main_url = f"https://vuhuv.com/?k=1&p=1&d=1&q={quote(url.split('q=')[1])}"
            
            start_time = time.time()
            session_response = self.session.get(main_url, headers=headers, timeout=1.5, verify=False)
            session_elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Vuhuv session: {session_response.status_code} in {session_elapsed:.2f}s", file=sys.stderr)
            
            session_response.raise_for_status()
            
            # Step 2: Get actual results with session
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Vuhuv results: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
            
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Vuhuv Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Vuhuv Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Vuhuv Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Vuhuv parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Find main results container
        results_container = soup.find('div', {'id': 'sonuclar', 'class': 'sonuclar-web'})
        if not results_container:
            if debug:
                print(f"[DEBUG] Vuhuv no results container found", file=sys.stderr)
            return results
        
        # Find all result items
        items = results_container.find_all('div', {'class': 'sonuc'})
        
        if debug:
            print(f"[DEBUG] Vuhuv found {len(items)} result items", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Skip non-search results (like related searches)
                if item.find('div', {'id': 'benzeraramalar'}):
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: skipping related searches", file=sys.stderr)
                    continue
                
                # Find the main link
                link_elem = item.find('a', href=True)
                if not link_elem:
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: no link found", file=sys.stderr)
                    continue
                
                url = link_elem.get('href', '')
                if not url or url.startswith('?') or url.startswith('#'):
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: invalid URL {url}", file=sys.stderr)
                    continue
                
                # Get title from span inside link
                title_elem = link_elem.find('span')
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: no title span found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                if not title:
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: empty title", file=sys.stderr)
                    continue
                
                # Get snippet from ins tag
                snippet = ''
                snippet_elem = item.find('ins')
                if snippet_elem:
                    snippet = snippet_elem.get_text(strip=True)
                
                # Block unwanted domains
                blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'wufazhuce.com']
                if any(blocked in url for blocked in blocked_domains):
                    if debug:
                        print(f"[DEBUG] Vuhuv item {idx}: blocked domain {url}", file=sys.stderr)
                    continue
                
                results.append({
                    'title': title,
                    'url': url,
                    'snippet': snippet,
                    'source': 'vuhuv'
                })
                
                if debug:
                    print(f"[DEBUG] Vuhuv item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                    
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Vuhuv item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Vuhuv final results: {len(results)}", file=sys.stderr)
        
        return results


class StartpageParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('startpage')
        
        if debug:
            print(f"[DEBUG] Startpage Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Startpage HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Startpage Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Startpage Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Startpage Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Startpage parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try to extract data from the new React SSR format
        try:
            # Look for the script tag containing the hydration data
            script_tags = soup.find_all('script', string=lambda text: text and 'window.dispatchEvent' in text)
            
            for script_tag in script_tags:
                script_content = script_tag.string
                
                # Extract JSON data from the hydration script
                if 'window.dispatchEvent' in script_content and 'results' in script_content:
                    # Find the JSON data between parentheses
                    start_marker = 'window.dispatchEvent(new CustomEvent(\'app:ssr-data\', '
                    if start_marker in script_content:
                        start = script_content.find(start_marker) + len(start_marker)
                        # Find the matching closing parenthesis
                        paren_count = 1
                        end = start
                        while end < len(script_content) and paren_count > 0:
                            if script_content[end] == '(':
                                paren_count += 1
                            elif script_content[end] == ')':
                                paren_count -= 1
                            end += 1
                        
                        json_str = script_content[start:end-1]
                        
                        if debug:
                            print(f"[DEBUG] Startpage found hydration data: {len(json_str)} chars", file=sys.stderr)
                        
                        import json
                        try:
                            data = json.loads(json_str)
                            
                            # Navigate through the data structure to find results
                            detail = data.get('detail', {})
                            if 'results' in detail:
                                web_results = detail['results']
                                
                                if debug:
                                    print(f"[DEBUG] Startpage found {len(web_results)} results in hydration data", file=sys.stderr)
                                
                                for idx, item in enumerate(web_results[:15], 1):
                                    try:
                                        title = item.get('title', '')
                                        url = item.get('url', '')
                                        snippet = item.get('description', item.get('snippet', ''))
                                        
                                        # Remove HTML tags from title
                                        if title:
                                            title = BeautifulSoup(title, 'lxml').get_text()
                                        
                                        # Block unwanted domains
                                        if url:
                                            blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'app.wufazhuce.com', 'm.wufazhuce.com', 'one.wufazhuce.com', 'wufazhuce.com', 'asd.pics']
                                            if any(blocked in url for blocked in blocked_domains):
                                                if debug:
                                                    print(f"[DEBUG] Startpage item {idx}: blocked domain {url}", file=sys.stderr)
                                                continue
                                        
                                        if title and url:
                                            results.append({'title': title, 'url': url, 'snippet': snippet, 'source': 'startpage'})
                                            if debug:
                                                print(f"[DEBUG] Startpage item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                                    except Exception as e:
                                        if debug:
                                            print(f"[DEBUG] Startpage item {idx} error: {e}", file=sys.stderr)
                                        continue
                                
                                break  # Found results, exit loop
                        except json.JSONDecodeError as e:
                            if debug:
                                print(f"[DEBUG] Startpage JSON decode error: {e}", file=sys.stderr)
                            continue
        except Exception as e:
            if debug:
                print(f"[DEBUG] Startpage hydration parsing error: {e}", file=sys.stderr)
        
        # Fallback: Try to parse visible HTML results if no hydration data found
        if not results:
            if debug:
                print(f"[DEBUG] Startpage trying HTML fallback parsing", file=sys.stderr)
            
            # Try to find results in the rendered HTML
            result_selectors = [
                '.result',
                '[data-testid="result"]',
                '.w-gl',
                '.algo'
            ]
            
            for selector in result_selectors:
                items = soup.select(selector)
                if items:
                    if debug:
                        print(f"[DEBUG] Startpage found {len(items)} items with selector: {selector}", file=sys.stderr)
                    
                    for idx, item in enumerate(items[:15], 1):
                        try:
                            # Try to find title and URL
                            title_elem = item.select_one('a[href]')
                            if not title_elem:
                                continue
                            
                            title = title_elem.get_text(strip=True)
                            url = title_elem.get('href', '')
                            
                            # Get snippet
                            snippet = ''
                            snippet_elem = item.select_one('.result-snippet, .snippet, p')
                            if snippet_elem:
                                snippet = snippet_elem.get_text(strip=True)
                            
                            if title and url:
                                results.append({'title': title, 'url': url, 'snippet': snippet, 'source': 'startpage'})
                                if debug:
                                    print(f"[DEBUG] Startpage HTML item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                        except Exception as e:
                            if debug:
                                print(f"[DEBUG] Startpage HTML item {idx} error: {e}", file=sys.stderr)
                            continue
                    
                    if results:
                        break
        
        if debug:
            print(f"[DEBUG] Startpage final results: {len(results)}", file=sys.stderr)
        
        return results


class BraveParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('brave')
        
        # Brave için özel header ayarları - brotli'yi kaldır
        headers.update({
            'Accept-Encoding': 'gzip, deflate',  # brotli'yi kaldır
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        
        if debug:
            print(f"[DEBUG] Brave Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True, stream=False)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Brave HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
            
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Brave Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Brave Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Brave Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Brave parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try multiple selectors for Brave results
        selectors = [
            'div.snippet',
            '[data-type="web"]',
            '.result-wrapper',
            'div[data-pos]',
        ]
        
        items = []
        for selector in selectors:
            items = soup.select(selector)
            if items:
                if debug:
                    print(f"[DEBUG] Brave found {len(items)} items with selector: {selector}", file=sys.stderr)
                break
        
        if not items and debug:
            print(f"[DEBUG] Brave no items found with any selector", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Skip non-web results
                if item.get('data-type') and item.get('data-type') != 'web':
                    if debug:
                        print(f"[DEBUG] Brave item {idx}: skipping non-web result", file=sys.stderr)
                    continue
                
                # Try multiple title selectors
                title_elem = None
                title_selectors = [
                    '.title',
                    '.search-snippet-title',
                    'a .title',
                    'h2 a',
                    'h3 a',
                ]
                
                for sel in title_selectors:
                    title_elem = item.select_one(sel)
                    if title_elem:
                        break
                
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] Brave item {idx}: no title found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                
                # Get URL from parent link
                url = ''
                link_elem = item.select_one('a[href]')
                if link_elem:
                    url = link_elem.get('href', '')
                
                if not title or not url:
                    if debug:
                        print(f"[DEBUG] Brave item {idx}: missing title or url", file=sys.stderr)
                    continue
                
                # Block unwanted domains
                blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'wufazhuce.com']
                if any(blocked in url for blocked in blocked_domains):
                    if debug:
                        print(f"[DEBUG] Brave item {idx}: blocked domain {url}", file=sys.stderr)
                    continue
                
                # Get snippet
                snippet = ''
                snippet_selectors = [
                    '.content',
                    '.generic-snippet .content',
                    'p',
                    '.description'
                ]
                for sel in snippet_selectors:
                    snippet_elem = item.select_one(sel)
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                        break
                
                results.append({
                    'title': title,
                    'url': url,
                    'snippet': snippet,
                    'source': 'brave'
                })
                
                if debug:
                    print(f"[DEBUG] Brave item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                    
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Brave item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Brave final results: {len(results)}", file=sys.stderr)
        
        return results


class EcosiaParser:
    def __init__(self):
        self.header_manager = HeaderManager()
        self.session = requests.Session()
    
    def fetch(self, url: str, debug: bool = False) -> Optional[str]:
        headers = self.header_manager.get_random_headers('ecosia')
        
        # Ecosia için özel header ayarları - curl komutundaki gibi
        headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': 'https://www.google.com/',
            'Sec-Ch-Ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'cross-site',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        
        # Chrome user agent kullan
        headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        
        if debug:
            print(f"[DEBUG] Ecosia Headers: User-Agent={headers['User-Agent'][:50]}...", file=sys.stderr)
        
        try:
            start_time = time.time()
            response = self.session.get(url, headers=headers, timeout=1.5, verify=False, allow_redirects=True, stream=False)
            elapsed = time.time() - start_time
            
            if debug:
                print(f"[DEBUG] Ecosia HTTP: {response.status_code} in {elapsed:.2f}s, {len(response.content)} bytes", file=sys.stderr)
            
            response.raise_for_status()
            return response.text
            
        except requests.exceptions.Timeout:
            if debug:
                print(f"[DEBUG] Ecosia Timeout after 1.5s", file=sys.stderr)
            return None
        except requests.exceptions.RequestException as e:
            if debug:
                print(f"[DEBUG] Ecosia Request Error: {e}", file=sys.stderr)
            return None
        except Exception as e:
            if debug:
                print(f"[DEBUG] Ecosia Unknown Error: {e}", file=sys.stderr)
            return None
    
    def parse(self, html: str, debug: bool = False) -> List[Dict]:
        if debug:
            print(f"[DEBUG] Ecosia parsing HTML: {len(html)} chars", file=sys.stderr)
        
        soup = BeautifulSoup(html, 'lxml')
        results = []
        
        # Try multiple selectors for Ecosia results
        selectors = [
            'article[data-test-id="organic-result"]',
            '.result.web-result',
            'article.result',
            '[data-test-id="organic-result"]',
        ]
        
        items = []
        for selector in selectors:
            items = soup.select(selector)
            if items:
                if debug:
                    print(f"[DEBUG] Ecosia found {len(items)} items with selector: {selector}", file=sys.stderr)
                break
        
        if not items and debug:
            print(f"[DEBUG] Ecosia no items found with any selector", file=sys.stderr)
        
        for idx, item in enumerate(items[:15], 1):
            try:
                # Try multiple title selectors - Ecosia specific
                title_elem = None
                title_selectors = [
                    'h2[data-test-id="result-title"] a',
                    '[data-test-id="result-title"] a',
                    'h2 a[data-test-id="result-link"]',
                    'a[data-test-id="result-link"]',
                    '.result__title a',
                    'h2 a',
                ]
                
                for sel in title_selectors:
                    title_elem = item.select_one(sel)
                    if title_elem:
                        break
                
                if not title_elem:
                    if debug:
                        print(f"[DEBUG] Ecosia item {idx}: no title found", file=sys.stderr)
                    continue
                
                title = title_elem.get_text(strip=True)
                url = title_elem.get('href', '')
                
                if not title or not url:
                    if debug:
                        print(f"[DEBUG] Ecosia item {idx}: missing title or url - title: {bool(title)}, url: {bool(url)}", file=sys.stderr)
                    continue
                
                # Block unwanted domains
                blocked_domains = ['zhihu.com', 'movie.douban.com', 'douban.com', 'wufazhuce.com']
                if any(blocked in url for blocked in blocked_domains):
                    if debug:
                        print(f"[DEBUG] Ecosia item {idx}: blocked domain {url}", file=sys.stderr)
                    continue
                
                # Get snippet - Ecosia specific
                snippet = ''
                snippet_selectors = [
                    'p[data-test-id="web-result-description"]',
                    '[data-test-id="web-result-description"]',
                    '.result__description p',
                    '.web-result__description',
                    'p',
                    '.description'
                ]
                for sel in snippet_selectors:
                    snippet_elem = item.select_one(sel)
                    if snippet_elem:
                        snippet = snippet_elem.get_text(strip=True)
                        break
                
                results.append({
                    'title': title,
                    'url': url,
                    'snippet': snippet,
                    'source': 'ecosia'
                })
                
                if debug:
                    print(f"[DEBUG] Ecosia item {idx}: {title[:30]}... -> {url[:50]}...", file=sys.stderr)
                    
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Ecosia item {idx} error: {e}", file=sys.stderr)
                continue
        
        if debug:
            print(f"[DEBUG] Ecosia final results: {len(results)}", file=sys.stderr)
        
        return results


class RMSrespect:
    def __init__(self):
        self.bing = BingParser()
        self.ddg = DuckDuckGoParser()
        self.ask = AskParser()
        self.startpage = StartpageParser()
        self.vuhuv = VuhuvParser()
        self.yahoo = YahooParser()
        self.brave = BraveParser()
        self.ecosia = EcosiaParser()
    
    def search(self, query: str, debug: bool = False, region: str = "global") -> List[Dict]:
        start_time = time.time()
        
        self.bing.header_manager.current_region = region
        self.ddg.header_manager.current_region = region
        self.startpage.header_manager.current_region = region
        self.vuhuv.header_manager.current_region = region
        self.yahoo.header_manager.current_region = region
        self.brave.header_manager.current_region = region
        self.ecosia.header_manager.current_region = region
        self.ask.header_manager.current_region = region
        
        if debug:
            print(f"[DEBUG] Starting search for: {query}", file=sys.stderr)
        
        executor = ThreadPoolExecutor(max_workers=8)
        futures = {
            'bing': executor.submit(self._search_bing, query, debug, region),
            'ddg': executor.submit(self._search_ddg, query, debug, region),
            'startpage': executor.submit(self._search_startpage, query, debug),
            'vuhuv': executor.submit(self._search_vuhuv, query, debug),
            'yahoo': executor.submit(self._search_yahoo, query, debug),
            'brave': executor.submit(self._search_brave, query, debug),
            'ecosia': executor.submit(self._search_ecosia, query, debug),
            'ask': executor.submit(self._search_ask, query, debug),
        }
        slog(f"    [RMS] [+{time.time()-start_time:.4f}s] executor_created 8_futures_submitted")
        
        # Track completion times and results
        engine_times = {}
        completed_engines = {}
        
        # Wait for engines and check early return conditions
        slog(f"    [RMS] [+{time.time()-start_time:.4f}s] as_completed_loop_start timeout=1.5")
        try:
            for completed in as_completed(futures.values(), timeout=1.5):
                for engine_name, future in futures.items():
                    if future == completed:
                        try:
                            result = completed.result()
                            current_time = time.time()
                            elapsed = current_time - start_time
                            engine_times[engine_name] = elapsed
                            completed_engines[engine_name] = result
                            
                            # Only count successful results (non-empty)
                            if len(result) > 0:
                                slog(f"    [RMS] [+{elapsed:.4f}s] {engine_name} completed results={len(result)}")
                                
                                if debug:
                                    print(f"[DEBUG] {engine_name.capitalize()} completed in {elapsed:.2f}s - returned {len(result)} results", file=sys.stderr)
                                
                                # Ask and Bing are NEVER counted towards the required engine threshold
                                valid_engines = sum(1 for name, res in completed_engines.items() if name not in ['ask', 'bing'] and len(res) > 0)
                                
                                bing_results = completed_engines.get('bing', [])
                                ddg_results = completed_engines.get('ddg', [])
                                startpage_results = completed_engines.get('startpage', [])
                                vuhuv_results = completed_engines.get('vuhuv', [])
                                yahoo_results = completed_engines.get('yahoo', [])
                                brave_results = completed_engines.get('brave', [])
                                ecosia_results = completed_engines.get('ecosia', [])
                                ask_results = completed_engines.get('ask', [])
                                
                                # Perform merge instantly to check result count
                                # Ask and Bing are EXCLUDED from triggering this override
                                valid_merged = self._merge([], ddg_results, startpage_results, vuhuv_results, yahoo_results, brave_results, ecosia_results, [], debug=False)
                                
                                should_return = False
                                condition = ""
                                
                                # 1. Override Rule: Total Merged Results (excluding Ask and Bing) >= 10
                                if len(valid_merged) >= 10:
                                    should_return = True
                                    condition = f"Total valid merged results > 10 ({len(valid_merged)}) at {elapsed:.2f}s"
                                # 2. Time-based Rules
                                elif valid_engines >= 1 and elapsed <= 0.50:
                                    should_return = True
                                    condition = f"1+ valid engine at {elapsed:.2f}s (<=0.50s)"
                                elif valid_engines >= 1 and elapsed <= 0.75:
                                    should_return = True
                                    condition = f"1+ valid engine at {elapsed:.2f}s (<=0.75s)"
                                elif valid_engines >= 2 and elapsed <= 1.00:
                                    should_return = True
                                    condition = f"2+ valid engines at {elapsed:.2f}s (<=1.00s)"
                                elif valid_engines >= 2 and elapsed <= 1.25:
                                    should_return = True
                                    condition = f"2+ valid engines at {elapsed:.2f}s (<=1.25s)"
                                elif valid_engines >= 3 and elapsed <= 1.50:
                                    should_return = True
                                    condition = f"3+ valid engines at {elapsed:.2f}s (<=1.50s)"
                                elif valid_engines >= 3 and elapsed <= 1.75:
                                    should_return = True
                                    condition = f"3+ valid engines at {elapsed:.2f}s (<=1.75s)"
                                elif valid_engines >= 3 and elapsed <= 2.00:
                                    should_return = True
                                    condition = f"3+ valid engines at {elapsed:.2f}s (<=2.00s)"
                                
                                # Early return conditions
                                if should_return:
                                    # Calculate the FULL merged list including Ask and Bing for the final return
                                    merged = self._merge(bing_results, ddg_results, startpage_results, vuhuv_results, yahoo_results, brave_results, ecosia_results, ask_results, debug)
                                    
                                    # Still require at least 10 results to not ruin the user experience
                                    if len(merged) >= 10:
                                        if debug:
                                            print(f"[DEBUG] Early return: {condition} | Total valid: {valid_engines}", file=sys.stderr)
                                            
                                        # Don't wait for executor to close
                                        executor.shutdown(wait=False)
                                        
                                        end_time = time.time()
                                        elapsed = end_time - start_time
                                        
                                        slog(f"    [RMS] [+{elapsed:.4f}s] EARLY_RETURN merged={len(merged)} condition={condition if debug else 'n/a'}")
                                        
                                        if debug:
                                            print(f"[DEBUG] Final merged results: {len(merged)} - Completed in {elapsed:.2f} seconds", file=sys.stderr)
                                        else:
                                            print(f"Search completed in {elapsed:.2f} seconds", file=sys.stderr)
                                        
                                        return merged
                                    else:
                                        if debug:
                                            print(f"[DEBUG] Condition '{condition}' met, but merged results ({len(merged)}) < 10, waiting for more engines", file=sys.stderr)
                            else:
                                if debug:
                                    print(f"[DEBUG] {engine_name.capitalize()} completed in {engine_times[engine_name]:.2f}s - returned 0 results (not counted)", file=sys.stderr)
                        except Exception as e:
                            completed_engines[engine_name] = []
                        break
        except:
            slog(f"    [RMS] [+{time.time()-start_time:.4f}s] as_completed_timeout_or_exception")
            pass
        
        # If no early return, use whatever completed so far (NO additional waiting)
        slog(f"    [RMS] [+{time.time()-start_time:.4f}s] FALLBACK using completed engines only")
        bing_results = completed_engines.get('bing', [])
        ddg_results = completed_engines.get('ddg', [])
        startpage_results = completed_engines.get('startpage', [])
        vuhuv_results = completed_engines.get('vuhuv', [])
        yahoo_results = completed_engines.get('yahoo', [])
        brave_results = completed_engines.get('brave', [])
        ecosia_results = completed_engines.get('ecosia', [])
        ask_results = completed_engines.get('ask', [])
        
        executor.shutdown(wait=False)
        slog(f"    [RMS] [+{time.time()-start_time:.4f}s] fallback_shutdown(wait=False) bing={len(bing_results)} ddg={len(ddg_results)} ask={len(ask_results)} startpage={len(startpage_results)} vuhuv={len(vuhuv_results)} yahoo={len(yahoo_results)} brave={len(brave_results)} ecosia={len(ecosia_results)}")
        
        merged = self._merge(bing_results, ddg_results, startpage_results, vuhuv_results, yahoo_results, brave_results, ecosia_results, ask_results, debug)
        end_time = time.time()
        elapsed = end_time - start_time
        
        slog(f"    [RMS] [+{elapsed:.4f}s] FALLBACK_RETURN merged={len(merged)}")
        
        if debug:
            print(f"[DEBUG] Final merged results: {len(merged)} - Completed in {elapsed:.2f} seconds", file=sys.stderr)
        else:
            print(f"Search completed in {elapsed:.2f} seconds", file=sys.stderr)
        
        return merged
    
    def _search_bing(self, query: str, debug: bool = False, region: str = "global") -> List[Dict]:
        _t0 = time.time()
        if region == "global":
            url = f'https://www.bing.com/search?q={quote(query)}&setmkt=en-US&cc=US&setlang=en&first=0'
        else:
            url = f'https://www.bing.com/search?q={quote(query)}&setmkt={region.lower()}-{region.upper()}&cc={region.upper()}&setlang={region.lower()}&first=0'
        if debug:
            print(f"[DEBUG] Bing URL: {url}", file=sys.stderr)
        html = self.bing.fetch(url, debug)
        slog(f"      [ENGINE:bing] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Bing HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.bing.parse(html, debug)
            slog(f"      [ENGINE:bing] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_ddg(self, query: str, debug: bool = False, region: str = "global") -> List[Dict]:
        _t0 = time.time()
        if region == "global":
            url = f'https://duckduckgo.com/html/?q={quote(query)}&kl=wt-wt'
        else:
            url = f'https://duckduckgo.com/html/?q={quote(query)}&kl={region.lower()}-{region.lower()}'
        if debug:
            print(f"[DEBUG] DDG URL: {url}", file=sys.stderr)
        html = self.ddg.fetch(url, debug)
        slog(f"      [ENGINE:ddg] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] DDG HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.ddg.parse(html, debug)
            slog(f"      [ENGINE:ddg] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_startpage(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://www.startpage.com/sp/search?query={quote(query)}'
        if debug:
            print(f"[DEBUG] Startpage URL: {url}", file=sys.stderr)
        html = self.startpage.fetch(url, debug)
        slog(f"      [ENGINE:startpage] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Startpage HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.startpage.parse(html, debug)
            slog(f"      [ENGINE:startpage] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_ask(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://www.ask.com/web?q={quote(query)}&ad=dirN&o=740004'
        if debug:
            print(f"[DEBUG] Ask URL: {url}", file=sys.stderr)
        html = self.ask.fetch(url, debug)
        slog(f"      [ENGINE:ask] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Ask HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.ask.parse(html, debug)
            slog(f"      [ENGINE:ask] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_vuhuv(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://vuhuv.com/veri2/?k=1&p=1&d=1&dh=0&q={quote(query)}'
        if debug:
            print(f"[DEBUG] Vuhuv URL: {url}", file=sys.stderr)
        html = self.vuhuv.fetch(url, debug)
        slog(f"      [ENGINE:vuhuv] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Vuhuv HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.vuhuv.parse(html, debug)
            slog(f"      [ENGINE:vuhuv] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_yahoo(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://search.yahoo.com/search?p={quote(query)}&fp=1'
        if debug:
            print(f"[DEBUG] Yahoo URL: {url}", file=sys.stderr)
        html = self.yahoo.fetch(url, debug)
        slog(f"      [ENGINE:yahoo] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Yahoo HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.yahoo.parse(html, debug)
            slog(f"      [ENGINE:yahoo] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_brave(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://search.brave.com/search?q={quote(query)}'
        if debug:
            print(f"[DEBUG] Brave URL: {url}", file=sys.stderr)
        html = self.brave.fetch(url, debug)
        slog(f"      [ENGINE:brave] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Brave HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.brave.parse(html, debug)
            slog(f"      [ENGINE:brave] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _search_ecosia(self, query: str, debug: bool = False) -> List[Dict]:
        _t0 = time.time()
        url = f'https://www.ecosia.org/search?q={quote(query)}'
        if debug:
            print(f"[DEBUG] Ecosia URL: {url}", file=sys.stderr)
        html = self.ecosia.fetch(url, debug)
        slog(f"      [ENGINE:ecosia] fetch elapsed={time.time()-_t0:.4f}s html={'ok' if html else 'none'}")
        if html:
            if debug:
                print(f"[DEBUG] Ecosia HTML fetched: {len(html)} chars", file=sys.stderr)
            results = self.ecosia.parse(html, debug)
            slog(f"      [ENGINE:ecosia] parse results={len(results)} total={time.time()-_t0:.4f}s")
            return results
        return []
    
    def _merge(self, bing: List[Dict], ddg: List[Dict], startpage: List[Dict], vuhuv: List[Dict], yahoo: List[Dict], brave: List[Dict], ecosia: List[Dict], ask: List[Dict], debug: bool = False) -> List[Dict]:
        merged = []
        seen = {}
        
        # Priority engines in order: vuhuv, ddg, startpage, ecosia, brave
        priority_engines = ['vuhuv', 'ddg', 'startpage', 'ecosia', 'brave']
        priority_results = {
            'vuhuv': vuhuv,
            'ddg': ddg, 
            'startpage': startpage,
            'ecosia': ecosia,
            'brave': brave
        }
        
        # Find first available priority engine with results
        selected_priority = None
        for engine in priority_engines:
            if priority_results[engine]:
                selected_priority = engine
                break
        
        if debug:
            print(f"[DEBUG] Selected priority engine: {selected_priority}", file=sys.stderr)
        
        # If we have a priority engine, add all its results first
        if selected_priority:
            priority_data = priority_results[selected_priority]
            for r in priority_data:
                dp = self._domain_path(r['url'])
                if dp not in seen:
                    seen[dp] = True
                    merged.append(r)
                    if debug:
                        print(f"[DEBUG] Added {selected_priority.upper()} (priority) #{len(merged)}: {r['title'][:50]}", file=sys.stderr)
        
        # Engine indices for round-robin (excluding the selected priority engine)
        indices = {
            'bing': 0,
            'ddg': 0, 
            'vuhuv': 0,
            'yahoo': 0,
            'brave': 0,
            'ecosia': 0,
            'ask': 0,
            'startpage': 0
        }
        
        engines = {
            'bing': bing,
            'ddg': ddg,
            'vuhuv': vuhuv, 
            'yahoo': yahoo,
            'brave': brave,
            'ecosia': ecosia,
            'ask': ask,
            'startpage': startpage
        }
        
        # Remove selected priority engine from round-robin
        if selected_priority:
            engines[selected_priority] = []
        
        if debug:
            total_before_priority = sum(len(results) for engine, results in engines.items() if engine != selected_priority)
            priority_count = len(priority_results.get(selected_priority, []))
            print(f"[DEBUG] Merging: {priority_count} {selected_priority or 'none'} (priority) + {len(bing)} bing + {len(ddg)} ddg + {len(vuhuv)} vuhuv + {len(yahoo)} yahoo + {len(brave)} brave + {len(ecosia)} ecosia + {len(startpage)} startpage + {len(ask)} ask", file=sys.stderr)
        
        # Round-robin pattern for remaining engines: 2 bing, 2 ddg, 2 vuhuv, 2 yahoo, 2 brave, 2 ecosia, 2 startpage, 2 ask, repeat...
        pattern = [
            ('bing', 2), ('ddg', 2), ('vuhuv', 2), ('yahoo', 2), 
            ('brave', 2), ('ecosia', 2), ('startpage', 2), ('ask', 2)
        ]
        
        pattern_index = 0
        
        while len(merged) < 15:
            engine_name, count = pattern[pattern_index % len(pattern)]
            pattern_index += 1
            
            added_this_round = 0
            engine_results = engines[engine_name]
            idx = indices[engine_name]
            
            # Try to add 'count' results from this engine
            while added_this_round < count and idx < len(engine_results) and len(merged) < 15:
                r = engine_results[idx]
                idx += 1
                dp = self._domain_path(r['url'])
                
                if dp not in seen:
                    seen[dp] = True
                    merged.append(r)
                    added_this_round += 1
                    
                    if debug:
                        print(f"[DEBUG] Added {engine_name.upper()} #{len(merged)}: {r['title'][:50]}", file=sys.stderr)
            
            indices[engine_name] = idx
            
            # If we couldn't fill all slots for this engine, try to fill remaining slots
            remaining_slots = count - added_this_round
            if remaining_slots > 0 and len(merged) < 15:
                # First try engines that haven't appeared in final list yet
                engines_in_final = set(r['source'] for r in merged)
                filled_by_invisible = False
                
                for backup_engine, backup_results in engines.items():
                    if (backup_results and 
                        indices[backup_engine] < len(backup_results) and 
                        backup_engine not in engines_in_final):
                        
                        backup_idx = indices[backup_engine]
                        backup_added = 0
                        
                        while (backup_added < remaining_slots and 
                               backup_idx < len(backup_results) and 
                               len(merged) < 15):
                            r = backup_results[backup_idx]
                            backup_idx += 1
                            dp = self._domain_path(r['url'])
                            
                            if dp not in seen:
                                seen[dp] = True
                                merged.append(r)
                                backup_added += 1
                                filled_by_invisible = True
                                
                                if debug:
                                    print(f"[DEBUG] Added {backup_engine.upper()} (invisible) #{len(merged)}: {r['title'][:50]}", file=sys.stderr)
                        
                        indices[backup_engine] = backup_idx
                        remaining_slots -= backup_added
                        
                        if remaining_slots <= 0:
                            break
                
                # If still have remaining slots and no invisible engines helped, use visible engines
                if remaining_slots > 0 and not filled_by_invisible and len(merged) < 15:
                    for backup_engine, backup_results in engines.items():
                        if (backup_results and 
                            indices[backup_engine] < len(backup_results) and 
                            backup_engine != engine_name):
                            
                            backup_idx = indices[backup_engine]
                            backup_added = 0
                            
                            while (backup_added < remaining_slots and 
                                   backup_idx < len(backup_results) and 
                                   len(merged) < 15):
                                r = backup_results[backup_idx]
                                backup_idx += 1
                                dp = self._domain_path(r['url'])
                                
                                if dp not in seen:
                                    seen[dp] = True
                                    merged.append(r)
                                    backup_added += 1
                                    
                                    if debug:
                                        print(f"[DEBUG] Added {backup_engine.upper()} (visible) #{len(merged)}: {r['title'][:50]}", file=sys.stderr)
                            
                            indices[backup_engine] = backup_idx
                            remaining_slots -= backup_added
                            
                            if remaining_slots <= 0:
                                break
            
            # If no engines have results left, break
            all_exhausted = True
            for engine, results in engines.items():
                if indices[engine] < len(results):
                    all_exhausted = False
                    break
            
            if all_exhausted:
                break
        
        if debug:
            final_counts = {}
            for result in merged:
                source = result['source']
                final_counts[source] = final_counts.get(source, 0) + 1
            print(f"[DEBUG] Final distribution: {final_counts}", file=sys.stderr)
        
        return merged[:15]
    
    def _domain_path(self, url: str) -> str:
        try:
            p = urlparse(url)
            return f"{p.netloc.lower()}{p.path.rstrip('/')}"
        except:
            return url


def main():
    if len(sys.argv) < 2:
        print("Usage: python metasearch/other_engines.py \"search query\" [--debug]")
        sys.exit(1)
    
    debug = '--debug' in sys.argv
    if debug:
        sys.argv.remove('--debug')
    
    query = ' '.join(sys.argv[1:])
    
    rms = RMSrespect()
    results = rms.search(query, debug)
    
    if not results:
        print("No results found.")
        return
    
    for i, r in enumerate(results, 1):
        src = r['source'].upper()
        print(f"[{i}] [{src}] {r['title']}")
        print(f"    {r['url']}")
        if r['snippet']:
            print(f"    {r['snippet'][:150]}...")
        print()
    
    print(f"Total {len(results)} results")


if __name__ == '__main__':
    main()