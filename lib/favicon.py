import asyncio
import logging
import re
import io
import base64
import time
from urllib.parse import urlparse, urljoin
from typing import Optional, Tuple, List

import httpx
from PIL import Image

_cache = {}
_color_cache = {}
_image_bytes_cache = {}
_provider_meta_cache = {}

_ICON_PRIORITY = {
    "manifest": 6,
    "apple-touch-icon": 5,
    "apple-touch-icon-precomposed": 4,
    "icon": 3,
    "shortcut icon": 2,
}

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"

_OUR_SYSTEM_PRIORITY = 3.0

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
            if image_bytes.startswith(b'<svg') or image_bytes.startswith(b'<?xml'):
                svg_text = image_bytes.decode('utf-8', errors='ignore')
                colors = re.findall(r'fill=["\']#([0-9a-fA-F]{6})["\']', svg_text)
                if not colors:
                    colors = re.findall(r'fill:[#]?([0-9a-fA-F]{6})', svg_text)
                if colors:
                    for c in colors:
                        if c.lower() not in ['ffffff', 'fff', '000000', '000']:
                            return f"#{c.lower()}"
                return None
            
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
    
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={"User-Agent": _UA}, verify=False) as client:
            resp = await client.get(origin)
            final_url = str(resp.url)
            html = resp.text
            icons = []
            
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
            
            if not best_url:
                best_url = f"{origin}/favicon.ico"
            
            if best_url:
                try:
                    img_headers = {"User-Agent": _UA, "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"}
                    img_r = await client.get(best_url, headers=img_headers)
                    if img_r.status_code == 200:
                        try:
                            main_color = ColorFinder.get_main_color(img_r.content)
                        except Exception:
                            main_color = None
                        
                        ct = img_r.headers.get("content-type", "image/x-icon").split(";")[0].strip()
                        _image_bytes_cache[parsed.netloc] = (img_r.content, ct)
                except Exception:
                    pass
                
    except Exception:
        if not best_url and origin:
            best_url = f"{origin}/favicon.ico"
        
    return best_url, main_color


async def _fetch_from_google_favicon(domain: str) -> Optional[str]:
    try:
        url = f"https://www.google.com/s2/favicons?domain={domain}&sz=128"
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True, verify=False) as client:
            resp = await client.get(url, headers={"User-Agent": _UA})
            if resp.status_code == 200 and len(resp.content) > 100:
                ct = resp.headers.get("content-type", "")
                if "image" in ct or len(resp.content) > 200:
                    _image_bytes_cache[domain] = (resp.content, ct.split(";")[0].strip())
                    return url
    except Exception:
        pass
    return None


async def _fetch_from_icon_horse(domain: str) -> Optional[str]:
    try:
        url = f"https://icon.horse/icon/{domain}"
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True, verify=False) as client:
            resp = await client.get(url, headers={"User-Agent": _UA})
            if resp.status_code == 200 and len(resp.content) > 100:
                ct = resp.headers.get("content-type", "")
                if "image" in ct or len(resp.content) > 200:
                    _image_bytes_cache[domain] = (resp.content, ct.split(";")[0].strip())
                    return url
    except Exception:
        pass
    return None


async def _fetch_from_favicon_im(domain: str) -> Optional[str]:
    try:
        url = f"https://favicon.im/{domain}"
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True, verify=False) as client:
            resp = await client.get(url, headers={"User-Agent": _UA})
            if resp.status_code == 200 and len(resp.content) > 100:
                ct = resp.headers.get("content-type", "")
                if "image" in ct or len(resp.content) > 200:
                    _image_bytes_cache[domain] = (resp.content, ct.split(";")[0].strip())
                    return url
    except Exception:
        pass
    return None


async def _race_providers(url: str) -> Tuple[Optional[str], Optional[str], str]:
    parsed = urlparse(url)
    domain = parsed.netloc

    our_result = [None, None]
    external_results = []

    async def run_our_system():
        try:
            best, color = await _fetch_favicon_from_site(url)
            our_result[0] = best
            our_result[1] = color
        except Exception:
            pass

    async def run_external(name, fetcher):
        try:
            result = await fetcher(domain)
            if result:
                external_results.append((name, result))
        except Exception:
            pass

    our_task = asyncio.create_task(run_our_system())
    ext_tasks = [
        asyncio.create_task(run_external("google", _fetch_from_google_favicon)),
        asyncio.create_task(run_external("icon_horse", _fetch_from_icon_horse)),
        asyncio.create_task(run_external("favicon_im", _fetch_from_favicon_im)),
    ]

    all_tasks = [our_task] + ext_tasks

    finished_count = 0
    winner_url = None
    winner_color = None
    winner_source = "none"

    while finished_count < len(all_tasks):
        done, _ = await asyncio.wait(all_tasks, timeout=5.0, return_when=asyncio.FIRST_COMPLETED)

        for task in done:
            finished_count += 1

        if our_result[0] and not winner_url:
            winner_url = our_result[0]
            winner_color = our_result[1]
            winner_source = "our_system"
            break

        if external_results and not winner_url:
            winner_url = external_results[0][1]
            winner_source = external_results[0][0]
            break

        if finished_count >= len(all_tasks):
            break

    if not winner_url and our_result[0]:
        winner_url = our_result[0]
        winner_color = our_result[1]
        winner_source = "our_system"

    if not winner_url and external_results:
        winner_url = external_results[0][1]
        winner_source = external_results[0][0]

    if not winner_url:
        winner_url = f"{parsed.scheme}://{domain}/favicon.ico"
        winner_source = "fallback"

    if winner_url and winner_source != "our_system":
        try:
            async with httpx.AsyncClient(timeout=3.0, follow_redirects=True, verify=False) as client:
                resp = await client.get(winner_url, headers={"User-Agent": _UA})
                if resp.status_code == 200:
                    ct = resp.headers.get("content-type", "image/x-icon").split(";")[0].strip()
                    _image_bytes_cache[domain] = (resp.content, ct)
                    winner_color = ColorFinder.get_main_color(resp.content)
        except Exception:
            pass

    print(f"[FAVICON] {domain}: source={winner_source}, url={winner_url}, color={winner_color}")

    return winner_url, winner_color, winner_source


async def _save_to_db_and_es(original_url: str, favicon_url: str, main_color: str = None):
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        u1 = original_url.rstrip('/')
        u2 = u1 + '/'
        
        async with pool.acquire() as conn:
            if main_color:
                result = await conn.execute("UPDATE pages SET favicon_url = $1, main_color = $2 WHERE url IN ($3, $4)", favicon_url, main_color, u1, u2)
            else:
                result = await conn.execute("UPDATE pages SET favicon_url = $1 WHERE url IN ($2, $3)", favicon_url, u1, u2)
            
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

async def _load_from_db(domain: str) -> Optional[dict]:
    try:
        from lib.db import Database
        pool = await Database.get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT favicon_url, main_color FROM pages WHERE url LIKE $1 AND favicon_url IS NOT NULL LIMIT 1",
                f"%{domain}%"
            )
            if row and row['favicon_url']:
                return {"url": row['favicon_url'], "color": row['main_color'] or "#3b82f6"}
    except Exception:
        pass
    return None


async def get_favicon_info(url: str) -> dict:
    parsed = urlparse(url)
    domain = parsed.netloc
    
    if domain in _cache and domain in _color_cache:
        return {"url": _cache[domain], "color": _color_cache[domain]}
    
    if domain in _cache:
        return {"url": _cache[domain], "color": _color_cache.get(domain, "#3b82f6")}

    db_result = await _load_from_db(domain)
    if db_result:
        _cache[domain] = db_result["url"]
        _color_cache[domain] = db_result["color"]
        return db_result

    try:
        best, color, source = await asyncio.wait_for(_race_providers(url), timeout=8.0)
        
        if best:
            _cache[domain] = best
            if color:
                _color_cache[domain] = color
            asyncio.create_task(_save_to_db_and_es(url, best, color))
            return {"url": best, "color": color or "#3b82f6"}
    except Exception:
        pass
    
    origin = f"{parsed.scheme}://{domain}"
    return {"url": f"{origin}/favicon.ico", "color": "#3b82f6"}


async def get_highres_favicon(url: str) -> Optional[str]:
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain in _cache: return _cache[domain]
        
        best, color, source = await asyncio.wait_for(_race_providers(url), timeout=8.0)
        if best:
            _cache[domain] = best
            if color: _color_cache[domain] = color
            return best
    except Exception:
        pass
    
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}/favicon.ico"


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
    try:
        best, color, source = await _race_providers(url)
        if best:
            _cache[domain] = best
            if color: _color_cache[domain] = color
            await _save_to_db_and_es(url, best, color)
    except Exception as e:
        print(f"[FAVICON] bg_worker error for {domain}: {e}")
