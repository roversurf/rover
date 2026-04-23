#!/usr/bin/env python3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict
from other_engines import RMSrespect
from other_search import get_reddit_result, get_mojeek_result


class MetaSearch:
    def __init__(self):
        self.rms = RMSrespect()
    
    def search(self, query: str, debug: bool = False) -> List[Dict]:
        start_time = time.time()
        
        if debug:
            print(f"[DEBUG] Starting metasearch for: {query}", file=sys.stderr)
        
        # Get results from all sources concurrently
        with ThreadPoolExecutor(max_workers=3) as executor:
            rms_future = executor.submit(self.rms.search, query, debug)
            reddit_future = executor.submit(get_reddit_result, query)
            mojeek_future = executor.submit(get_mojeek_result, query)
            
            # Get RMS results (Bing + DuckDuckGo merged)
            try:
                rms_results = rms_future.result()
                if debug:
                    print(f"[DEBUG] RMS returned {len(rms_results)} results", file=sys.stderr)
            except Exception as e:
                if debug:
                    print(f"[DEBUG] RMS failed: {e}", file=sys.stderr)
                rms_results = []
            
            # Get Reddit result
            try:
                reddit_result = reddit_future.result()
                if debug:
                    print(f"[DEBUG] Reddit returned {'1' if reddit_result else '0'} results", file=sys.stderr)
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Reddit failed: {e}", file=sys.stderr)
                reddit_result = None
            
            # Get Mojeek result
            try:
                mojeek_result = mojeek_future.result()
                if debug:
                    print(f"[DEBUG] Mojeek returned {'1' if mojeek_result else '0'} results", file=sys.stderr)
            except Exception as e:
                if debug:
                    print(f"[DEBUG] Mojeek failed: {e}", file=sys.stderr)
                mojeek_result = None
        
        # Merge results: RMS results with Reddit at position 4 and Mojeek at position 14
        merged = []
        
        # Add first 3 RMS results
        for i in range(min(3, len(rms_results))):
            merged.append(rms_results[i])
        
        # Add Reddit result at position 4 if available
        if reddit_result and len(merged) == 3:
            merged.append(reddit_result)
        
        # Fill remaining slots with RMS results (positions 5-13)
        rms_index = 3 if reddit_result else len(merged)
        while len(merged) < 13 and rms_index < len(rms_results):
            merged.append(rms_results[rms_index])
            rms_index += 1
        
        # Add Mojeek result at position 14 if available and we have 13 results
        if mojeek_result and len(merged) == 13:
            merged.append(mojeek_result)
        
        # Fill any remaining slots with RMS results
        while len(merged) < 15 and rms_index < len(rms_results):
            merged.append(rms_results[rms_index])
            rms_index += 1
        
        end_time = time.time()
        elapsed = end_time - start_time
        
        if debug:
            print(f"[DEBUG] Metasearch completed: {len(merged)} results in {elapsed:.2f} seconds", file=sys.stderr)
        else:
            print(f"Metasearch completed in {elapsed:.2f} seconds", file=sys.stderr)
        
        return merged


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