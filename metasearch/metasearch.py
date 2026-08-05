#!/usr/bin/env python3
import sys
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict

try:
    from metasearch.other_engines import RMSrespect
    from metasearch.other_search import get_reddit_result, get_mojeek_result
except ImportError:
    from other_engines import RMSrespect
    from other_search import get_reddit_result, get_mojeek_result


class MetaSearch:
    def __init__(self):
        self.rms = RMSrespect()

    def search(self, query: str, debug: bool = False, region: str = "global") -> List[Dict]:
        start_time = time.time()
        results = []
        lock = threading.Lock()
        event = threading.Event()

        def run_engine(name, search_fn):
            try:
                r = search_fn(query, debug, region)
                if r:
                    with lock:
                        results.extend(r)
                        if not event.is_set():
                            event.set()
            except:
                pass

        engines = [
            ('bing', lambda q, d, r: self.rms._search_bing(q, d, r)),
            ('ddg', lambda q, d, r: self.rms._search_ddg(q, d, r)),
            ('startpage', lambda q, d, r: self.rms._search_startpage(q, d)),
            ('yahoo', lambda q, d, r: self.rms._search_yahoo(q, d)),
            ('brave', lambda q, d, r: self.rms._search_brave(q, d)),
            ('ecosia', lambda q, d, r: self.rms._search_ecosia(q, d)),
        ]

        threads = []
        for name, fn in engines:
            t = threading.Thread(target=run_engine, args=(name, fn), daemon=True)
            t.start()
            threads.append(t)

        event.wait(timeout=0.5)

        elapsed = time.time() - start_time
        print(f"Metasearch completed in {elapsed:.2f}s ({len(results)} results)", file=sys.stderr)

        return results[:15]


def main():
    if len(sys.argv) < 2:
        print("Usage: python metasearch/metasearch.py \"search query\" [--debug]")
        sys.exit(1)
    
    debug = '--debug' in sys.argv
    if debug:
        sys.argv.remove('--debug')
    
    query = ' '.join(sys.argv[1:])
    
    meta = MetaSearch()
    results = meta.search(query, debug)
    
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