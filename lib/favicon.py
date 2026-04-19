import asyncio
import logging
import re
import io
import base64
from urllib.parse import urlparse, urljoin
from typing import Optional, Tuple, List

import httpx
from PIL import Image

_cache = {}
_color_cache = {}
_image_bytes_cache = {}  # domain -> (bytes, content_type_str)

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

def _pick_best_icon(icons: List[dict], perfect_size: int = 128) -> Optional[str]:
    if not icons: return None
    def score(icon: dict) -> tuple:
        href = icon.get("href", "")
        is_svg = 1 if href.endswith(".svg") or icon.get("format") == "svg" else 0
        rel = icon.get("rel", "icon").lower()
        priority = _ICON_PRIORITY.get(rel, 1)
        size = icon.get("size", 0)
        size_score = -abs(size - perfect_size) if size > 0 else -perfect_size
        return (is_svg, size_score, priority)
    
    icons.sort(key=score, reverse=True)
    return icons[0].get("href")

class ColorFinder:
    @staticmethod
    def get_main_color(image_bytes: bytes) -> Optional[str]:
        try:
            # Check if SVG
            if image_bytes.startswith(b'<svg') or image_bytes.startswith(b'<?xml'):
                # Extract fill colors from SVG
                svg_text = image_bytes.decode('utf-8', errors='ignore')
                colors = re.findall(r'fill=["\']#([0-9a-fA-F]{6})["\']', svg_text)
                if not colors:
                    colors = re.findall(r'fill:[#]?([0-9a-fA-F]{6})', svg_text)
                if colors:
                    # Return first non-white color
                    for c in colors:
                        if c.lower() not in ['ffffff', 'fff', '000000', '000']:
                            return f"#{c.lower()}"
                return None
            
            # PNG/JPG/WebP processing
            with Image.open(io.BytesIO(image_bytes)) as img:
                img = img.convert("RGBA")
                w, h = img.size
                step = 2 if (w * h) > 160*160 else 1
                weights = {}
                for y in range(0, h, step):
                    for x in range(0, w, step):
                        r, g, b, a = img.getpixel((x, y))
                        if a < 128: continue
                        weight = ((abs(r-g)**2 + abs(r-b)**2 + abs(g-b)**2) / 65535.0 * 1000.0) + 1
                        rgb = (r >> 3, g >> 3, b >> 3)
                        weights[rgb] = weights.get(rgb, 0) + weight
                if not weights: return None
                best = max(weights, key=weights.get)
                return "#{:02x}{:02x}{:02x}".format(best[0] << 3, best[1] << 3, best[2] << 3)
        except Exception: return None

class LetterIcon:
    @staticmethod
    def generate_svg(name: str, bg_color: str = "#3b82f6") -> str:
        letter = (name or "?")[0].upper()
        bg_color = bg_color.lstrip('#')
        r, g, b = int(bg_color[0:2], 16), int(bg_color[2:4], 16), int(bg_color[4:6], 16)
        lum = (0.2126*r + 0.7152*g + 0.0722*b) / 255
        fg = "#ffffff" if lum < 0.5 else "#333333"
        svg = f'<svg width="128" height="128" xmlns="http://www.w3.org/2000/svg"><rect width="128" height="128" fill="#{bg_color}"/><text x="50%" y="54%" font-family="Arial,sans-serif" font-size="80" font-weight="bold" fill="{fg}" text-anchor="middle" dominant-baseline="middle">{letter}</text></svg>'
        return f"data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}"

async def _fetch_favicon_from_site(base_url: str) -> Tuple[Optional[str], Optional[str]]:
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    best_url = None
    main_color = None
    
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={"User-Agent": ua}, verify=False) as client:
            resp = await client.get(origin)
            final_url = str(resp.url)
            html = resp.text
            icons = []
            
            # --- Link tags ---
            tags = re.findall(r'<link[^>]+>', html, re.I | re.DOTALL)
            for tag in tags:
                r_m = re.search(r'rel=["\']([^"\']+)["\']', tag, re.I)
                if r_m and any(x in r_m.group(1).lower() for x in ['icon', 'manifest', 'apple-touch-icon']):
                    rel = r_m.group(1).lower()
                    h_m = re.search(r'href=["\']([^"\']+)["\']', tag, re.I)
                    if h_m:
                        href = urljoin(final_url, h_m.group(1))
                        s_m = re.search(r'sizes=["\']([^"\']+)["\']', tag, re.I)
                        size = _parse_size(s_m.group(1)) if s_m else 0
                        icons.append({"rel": rel, "href": href, "size": size})

            # --- Manifest parsing ---
            for icon in [i for i in icons if "manifest" in i["rel"]]:
                try:
                    m_resp = await client.get(icon["href"])
                    if m_resp.status_code == 200:
                        m_data = m_resp.json()
                        for m_icon in m_data.get("icons", []):
                            m_href = urljoin(icon["href"], m_icon["src"])
                            m_size = _parse_size(m_icon.get("sizes", ""))
                            icons.append({"rel": "manifest", "href": m_href, "size": m_size})
                except Exception: 
                    pass

            best_url = _pick_best_icon(icons)
            
            # --- Hard Fallback ---
            # Cloudflare or Akamai protected sites (ChatGPT, StackOverflow) might block our HTML fetch 
            # and give us a CAPTCHA page with no icons. We forcefully fallback to /favicon.ico
            # without checking status, because the USER's browser might be able to load it!
            if not best_url:
                best_url = f"{origin}/favicon.ico"
            
            if best_url:
                try:
                    # Add image Accept headers to look less like a bot
                    img_headers = {"User-Agent": ua, "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"}
                    img_r = await client.get(best_url, headers=img_headers)
                    if img_r.status_code == 200:
                        try:
                            main_color = ColorFinder.get_main_color(img_r.content)
                            print(f"[FAVICON] Color extracted for {best_url}: {main_color}")
                        except Exception as color_err:
                            print(f"[FAVICON] Color extraction failed for {best_url}: {color_err}")
                            main_color = None
                        
                        # Cache raw bytes so API can serve directly (avoids ORB/CORS)
                        ct = img_r.headers.get("content-type", "image/x-icon").split(";")[0].strip()
                        _image_bytes_cache[parsed.netloc] = (img_r.content, ct)
                except Exception as e:
                    print(f"[FAVICON] Image fetch failed for {best_url}: {e}")
                    pass
                
    except Exception:
        # If the entire fetch fails (timeout/SSL error), assume standard favicon
        if not best_url and origin:
            best_url = f"{origin}/favicon.ico"
        
    return best_url, main_color

async def _save_to_db_and_es(original_url: str, favicon_url: str, main_color: str = None):
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        u1 = original_url.rstrip('/')
        u2 = u1 + '/'
        
        async with pool.acquire() as conn:
            # Try UPDATE first
            if main_color:
                result = await conn.execute("UPDATE pages SET favicon_url = $1, main_color = $2 WHERE url IN ($3, $4)", favicon_url, main_color, u1, u2)
            else:
                result = await conn.execute("UPDATE pages SET favicon_url = $1 WHERE url IN ($2, $3)", favicon_url, u1, u2)
            
            # If no rows updated, INSERT new row
            if result == "UPDATE 0":
                await conn.execute(
                    "INSERT INTO pages (url, favicon_url, main_color, crawled_at, created_at) VALUES ($1, $2, $3, NOW(), NOW()) ON CONFLICT (url) DO UPDATE SET favicon_url = $2, main_color = $3",
                    u1, favicon_url, main_color
                )
            
        from lib.search_engine import get_es_client, INDEX_NAME
        es = get_es_client()
        update_body = {"favicon_url": favicon_url}
        if main_color:
            update_body["main_color"] = main_color
            
        await es.update_by_query(
            index=INDEX_NAME,
            body={
                "query": {"terms": {"url.keyword": [u1, u2]}},
                "script": {"source": "ctx._source.favicon_url = params.fav; if (params.color != null) ctx._source.main_color = params.color", "params": {"fav": favicon_url, "color": main_color}}
            }
        )
    except Exception as e:
        print(f"[FAVICON] DB save error: {e}")
        pass

async def get_highres_favicon(url: str) -> Optional[str]:
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain in _cache: return _cache[domain]
        
        # Limit blocking time
        best, color = await asyncio.wait_for(_fetch_favicon_from_site(url), timeout=15.0)
        if best:
            _cache[domain] = best
            if color: _color_cache[domain] = color
            return best
    except Exception:
        pass
    
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}/favicon.ico"

async def get_favicon_info(url: str) -> dict:
    """Returns both the high-res favicon URL and its dominant color."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        
        # Check cache first
        if domain in _cache and domain in _color_cache:
            return {"url": _cache[domain], "color": _color_cache[domain]}
            
        best, color = await asyncio.wait_for(_fetch_favicon_from_site(url), timeout=10.0)
        
        if best:
            _cache[domain] = best
            if color: _color_cache[domain] = color
            return {"url": best, "color": color or "#3b82f6"}
    except Exception:
        pass
        
    p = urlparse(url)
    origin = f"{p.scheme}://{p.netloc}"
    return {"url": f"{origin}/favicon.ico", "color": "#3b82f6"}

def ensure_favicon(hit: dict) -> Optional[str]:
    existing = hit.get("favicon_url")
    if existing: return existing
    url = hit.get("url", "")
    if not url: return None
    domain = urlparse(url).netloc
    if domain in _cache: return _cache[domain]
    
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_bg_worker(url, domain))
    except Exception: pass
    
    return f"{urlparse(url).scheme}://{domain}/favicon.ico"

async def _bg_worker(url: str, domain: str):
    best, color = await _fetch_favicon_from_site(url)
    if best:
        _cache[domain] = best
        if color: _color_cache[domain] = color
        await _save_to_db_and_es(url, best, color)
