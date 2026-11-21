#!/usr/bin/env python3
import sys
import time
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

        # ── Birincil yol: RMSrespect'in tam pipeline'ı ──
        # 8 motor, as_completed akıllı erken dönüş, _merge sıralaması
        results = []
        try:
            results = self.rms.search(query, debug, region)
        except Exception as e:
            print(f"[MetaSearch] RMSrespect error: {e}", file=sys.stderr)

        # ── Yedek 1: Bireysel motorları sırayla dene ──
        if not results:
            print("[MetaSearch] Primary returned 0, trying individual fallbacks...", file=sys.stderr)
            fallback_engines = [
                ('bing',  lambda: self.rms._search_bing(query, debug, region)),
                ('yahoo', lambda: self.rms._search_yahoo(query, debug)),
                ('ddg',   lambda: self.rms._search_ddg(query, debug, region)),
                ('brave', lambda: self.rms._search_brave(query, debug)),
            ]
            seen = set()
            for name, fn in fallback_engines:
                if time.time() - start_time > 4.0:
                    break
                try:
                    res = fn()
                    if res:
                        for item in res:
                            u = item.get('url')
                            if u and u not in seen:
                                seen.add(u)
                                results.append(item)
                        print(f"[MetaSearch] Fallback {name}: +{len(res)} results", file=sys.stderr)
                        if len(results) >= 5:
                            break
                except Exception:
                    pass

        # ── Yedek 2: Mojeek son çare ──
        if not results:
            try:
                mojeek_res = get_mojeek_result(query)
                if mojeek_res:
                    if isinstance(mojeek_res, dict):
                        results.append(mojeek_res)
                    elif isinstance(mojeek_res, list):
                        results.extend(mojeek_res)
                    print(f"[MetaSearch] Mojeek fallback: {len(results)} results", file=sys.stderr)
            except Exception:
                pass

        elapsed = time.time() - start_time
        print(f"Metasearch completed in {elapsed:.2f}s ({len(results)} results)", file=sys.stderr)

        return results[:10]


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