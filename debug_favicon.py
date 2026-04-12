import asyncio
import httpx
import re
from urllib.parse import urljoin, urlparse

_ICON_PRIORITY = {
    "manifest": 6,
    "apple-touch-icon": 5,
    "apple-touch-icon-precomposed": 4,
    "icon": 3,
    "shortcut icon": 2,
}

def _parse_size(sizes_attr: str) -> int:
    if not sizes_attr: return 0
    attr_low = sizes_attr.lower()
    if "any" in attr_low: return 512
    best = 0
    for part in attr_low.split():
        if "x" in part:
            try:
                w, h = part.split("x", 1)
                best = max(best, int(w), int(h))
            except: continue
    return best

def _score_icon(icon, perfect_size=128):
    href = icon.get("href", "")
    is_svg = 1 if href.endswith(".svg") or icon.get("format") == "svg" else 0
    rel = icon.get("rel", "icon").lower()
    priority = _ICON_PRIORITY.get(rel, 1)
    size = icon.get("size", 0)
    size_score = -abs(size - perfect_size) if size > 0 else -perfect_size
    return (is_svg, size_score, priority)

async def debug_technopat():
    url = "https://www.chatgpt.com"
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    
    print(f"URL: {url}")
    
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={"User-Agent": ua}, verify=False) as client:
        try:
            resp = await client.get(url)
            final_url = str(resp.url)
            html = resp.text
            print(f"Status: {resp.status_code}")
            print(f"Final URL: {final_url}")
            print(f"HTML Size: {len(html)} bytes")
            
            icons = []
            
            # --- Link tags ---
            print("\n--- LINK TAGS ---")
            tags = re.findall(r'<link[^>]+>', html, re.I | re.DOTALL)
            for tag in tags:
                # Output all tags that might be related to icons
                r_m = re.search(r'rel=["\']([^"\']+)["\']', tag, re.I)
                if r_m and any(x in r_m.group(1).lower() for x in ['icon', 'manifest', 'apple-touch-icon']):
                    print(f"Found tag: {tag.strip()}")
                    
                    rel = r_m.group(1).lower()
                    h_m = re.search(r'href=["\']([^"\']+)["\']', tag, re.I)
                    if h_m:
                        href = urljoin(final_url, h_m.group(1))
                        s_m = re.search(r'sizes=["\']([^"\']+)["\']', tag, re.I)
                        size = _parse_size(s_m.group(1)) if s_m else 0
                        icons.append({"rel": rel, "href": href, "size": size, "tag": tag.strip()})
                elif "icon" in tag.lower():
                     print(f"Found tag with icon in it (no strict rel match): {tag.strip()}")

            # --- Manifest parsing ---
            for icon in [i for i in icons if "manifest" in i["rel"]]:
                try:
                    m_resp = await client.get(icon["href"])
                    if m_resp.status_code == 200:
                        m_data = m_resp.json()
                        for m_icon in m_data.get("icons", []):
                            m_href = urljoin(icon["href"], m_icon["src"])
                            m_size = _parse_size(m_icon.get("sizes", ""))
                            icons.append({"rel": "manifest", "href": m_href, "size": m_size, "tag": "from manifest"})
                except Exception as e:
                    print(f"Manifest parse error: {e}")

            # --- Standard fallback ---
            parsed = urlparse(final_url)
            ico_fallback = f"{parsed.scheme}://{parsed.netloc}/favicon.ico"
            icons.append({"rel": "shortcut icon", "href": ico_fallback, "size": 0, "tag": "hardcoded fallback"})

            # --- Scoring ---
            results = []
            for i in icons:
                results.append((_score_icon(i), i))
            
            results.sort(key=lambda x: x[0], reverse=True)

            print(f"\nFound {len(results)} candidates:")
            for score_tuple, info in results:
                print(f"Rel: {info['rel']} | Size: {info['size']} | Href: {info['href']}")

            if results:
                winner = results[0][1]
                print(f"\nWinner: {winner['href']}")
                print(f"Source: {winner['tag']}")
            else:
                print("\nNo icons found.")

        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(debug_technopat())
