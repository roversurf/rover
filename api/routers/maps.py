"""
Maps API Router - Mapbox Geocoding & POI Search
"""
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse, JSONResponse
import aiohttp
import asyncio
import json
import os
import math
from typing import Optional
import logging
import subprocess
from functools import lru_cache
import hashlib

router = APIRouter()
logger = logging.getLogger(__name__)

MAPBOX_TOKEN = os.getenv("MAPBOX_ACCESS_TOKEN")
MAPBOX_GEOCODING_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places"
# Multiple Overpass servers for redundancy
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

# Simple in-memory cache for POI results
_poi_cache = {}
_poi_cache_max_size = 100

_client = None


def _http():
    """Shared keep-alive HTTP client (no TLS handshake or process spawn per request)."""
    global _client
    import httpx
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(4.0, connect=1.5), follow_redirects=True,
            headers={"User-Agent": "RoverSearch/1.0 (+https://roversurf.com)"},
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20))
    return _client


def _ql_escape(text: str) -> str:
    import re as _re
    return _re.sub(r'([\\"\[\]().*+?^$|{}])', r"\\\1", text or "")[:80]


def _km(lat1, lon1, lat2, lon2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


async def _photon(q: str, lat, lon, limit: int) -> list[dict]:
    """Photon (OSM, free, ~0.2 s): places and named POIs, biased to the user's area."""
    params = {"q": q, "limit": limit}
    if lat is not None and lon is not None:
        params.update({"lat": lat, "lon": lon, "location_bias_scale": 0.3})
    r = await _http().get("https://photon.komoot.io/api/", params=params, timeout=2.0)
    if r.status_code != 200:
        return []
    out = []
    for f in r.json().get("features", []):
        p, (flon, flat) = f.get("properties", {}), f["geometry"]["coordinates"]
        name = p.get("name") or " ".join(x for x in (p.get("street"), p.get("housenumber")) if x)
        if not name:
            continue
        kind = "poi" if p.get("osm_key") in ("amenity", "tourism", "shop", "leisure", "historic", "building", "office") else \
            ("place" if p.get("type") in ("city", "town", "village", "district", "country", "state", "county", "locality") else "address")
        out.append({
            "id": int(p.get("osm_id") or 0), "name": name, "category": p.get("osm_value") or kind, "kind": kind,
            "coordinates": {"lat": flat, "lng": flon},
            "address": ", ".join(x for x in (p.get("street"), p.get("housenumber"), p.get("district")) if x) or None,
            "city": p.get("city") or p.get("county") or p.get("state"), "country": p.get("country"),
            "extent": p.get("extent"), "source": "osm",
        })
    return out


_nominatim_last = 0.0


async def _nominatim(q: str, lat, lon, limit: int) -> list[dict]:
    """Nominatim (OSM): great for landmarks. Its policy allows ~1 request/s, so
    when called more often we skip it (Mapbox still answers) instead of queueing."""
    global _nominatim_last
    import time as _t
    if _t.time() - _nominatim_last < 1.0:
        return []
    _nominatim_last = _t.time()
    params = {"q": q, "format": "jsonv2", "limit": min(limit, 20), "addressdetails": 1}
    if lat is not None and lon is not None:
        d = 0.5
        params["viewbox"] = f"{lon - d},{lat + d},{lon + d},{lat - d}"  # preference, not a hard bound
    r = await _http().get("https://nominatim.openstreetmap.org/search", params=params, timeout=2.0)
    if r.status_code != 200:
        return []
    out = []
    for it in r.json() or []:
        if not isinstance(it, dict) or "lat" not in it:
            continue
        addr = it.get("address") or {}
        cat = it.get("category") or it.get("class") or ""
        kind = "poi" if cat in ("amenity", "tourism", "shop", "leisure", "historic", "office", "building") else \
            ("place" if cat in ("place", "boundary") else "address")
        out.append({
            "id": int(it.get("osm_id") or 0), "name": it.get("name") or it.get("display_name", "").split(",")[0],
            "category": it.get("type") or kind, "kind": kind,
            "coordinates": {"lat": float(it["lat"]), "lng": float(it["lon"])},
            "address": it.get("display_name"), "city": addr.get("city") or addr.get("town") or addr.get("province"),
            "extent": it.get("boundingbox"), "source": "osm",
        })
    return out


async def _mapbox(q: str, lat, lon, limit: int) -> list[dict]:
    if not MAPBOX_TOKEN:
        return []
    params = {"access_token": MAPBOX_TOKEN, "limit": min(limit, 10)}
    if lat is not None and lon is not None:
        params["proximity"] = f"{lon},{lat}"
    from urllib.parse import quote
    r = await _http().get(f"{MAPBOX_GEOCODING_URL}/{quote(q)}.json", params=params, timeout=2.0)
    if r.status_code != 200:
        return []
    out = []
    for f in r.json().get("features", []):
        types = f.get("place_type", [])
        kind = "poi" if "poi" in types else ("place" if set(types) & {"place", "region", "country", "district"} else "address")
        out.append({
            "id": abs(hash(f.get("id", ""))) % 10**9, "name": f.get("text") or f.get("place_name", ""),
            "category": (f.get("properties") or {}).get("category", kind).split(",")[0], "kind": kind,
            "coordinates": {"lat": f["center"][1], "lng": f["center"][0]},
            "address": f.get("place_name"), "extent": f.get("bbox"), "source": "mapbox",
        })
    return out


@router.get("/maps/search")
async def maps_search(
    q: str = Query(..., min_length=1, max_length=200),
    lat: Optional[float] = Query(None), lon: Optional[float] = Query(None),
    limit: int = Query(20, ge=1, le=50),
):
    """One fast call for the map tab: OSM (Photon) and Mapbox raced, cached, ranked by relevance + distance."""
    from lib import cache as _cache
    import time as _t
    t0 = _t.time()
    area = (f"{lat:.1f}", f"{lon:.1f}") if lat is not None and lon is not None else ("", "")
    key = _cache.make_key("maps", q.strip().lower(), *area, limit)
    hit = await _cache.get("maps", key)
    if hit and hit["age"] < 3 * 86400:
        return JSONResponse({**hit["data"], "cached": True, "took_ms": round((_t.time() - t0) * 1000, 1)})

    tasks = {"osm": asyncio.ensure_future(_nominatim(q, lat, lon, limit)),
             "photon": asyncio.ensure_future(_photon(q, lat, lon, limit)),
             "mapbox": asyncio.ensure_future(_mapbox(q, lat, lon, limit))}
    loop = asyncio.get_running_loop()
    deadline = loop.time() + 1.0
    pending = set(tasks.values())
    done = set()
    # Return as soon as Mapbox and one OSM source are in (usually ~0.5 s), at most 1 s.
    while pending and loop.time() < deadline:
        d, pending = await asyncio.wait(pending, timeout=deadline - loop.time(), return_when=asyncio.FIRST_COMPLETED)
        done |= d
        if tasks["mapbox"] in done and (tasks["osm"] in done or tasks["photon"] in done):
            break
    for t in pending:
        t.cancel()
    got = {}
    for name, t in tasks.items():
        try:
            got[name] = t.result() if t in done else []
        except Exception:
            got[name] = []
    places, seen = [], []
    got["osm"] = got["osm"] + got.pop("photon")
    # Landmarks and shops first (OSM is strong there), then streets/addresses.
    for name in ("osm", "mapbox"):
        got[name].sort(key=lambda p: {"poi": 0, "place": 1}.get(p["kind"], 2))
    for i in range(max(len(got["osm"]), len(got["mapbox"]))):
        for src in ("osm", "mapbox"):
            if i < len(got[src]):
                p = got[src][i]
                c = p["coordinates"]
                if any(abs(c["lat"] - s[0]) < 0.0005 and abs(c["lng"] - s[1]) < 0.0005 for s in seen):
                    continue
                seen.append((c["lat"], c["lng"]))
                if lat is not None and lon is not None:
                    p["distance"] = round(_km(lat, lon, c["lat"], c["lng"]) * 1000)
                places.append(p)
    places = places[:limit]
    body = {"query": q, "results": places, "total": len(places),
            "focus": places[0] if places else None}
    if places:
        asyncio.create_task(_cache.put("maps", key, q, body, quality=len(places)))
    return JSONResponse({**body, "cached": False, "took_ms": round((_t.time() - t0) * 1000, 1)})


@router.get("/maps/geocode")
async def geocode_location(
    q: str = Query(..., min_length=1, description="Search query (address, city, etc.)"),
    limit: int = Query(5, ge=1, le=10, description="Number of results"),
    language: str = Query("en", description="Response language"),
    proximity: str = Query(None, description="Proximity bias: 'lon,lat' to prioritize nearby results")
):
    """
    Geocoding: Convert address/place name to coordinates using Mapbox
    """
    if not MAPBOX_TOKEN:
        raise HTTPException(status_code=500, detail="Mapbox token not configured")
    
    try:
        url = f"{MAPBOX_GEOCODING_URL}/{q}.json"
        params = {
            "access_token": MAPBOX_TOKEN,
            "limit": limit,
            "language": language
        }
        
        # Add proximity if provided (helps find nearby results first)
        if proximity:
            params["proximity"] = proximity
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    raise HTTPException(status_code=resp.status, detail="Mapbox API error")
                
                data = await resp.json()
                
                # Format results
                results = []
                for feature in data.get("features", []):
                    results.append({
                        "name": feature.get("place_name"),
                        "coordinates": {
                            "lng": feature["center"][0],
                            "lat": feature["center"][1]
                        },
                        "type": feature.get("place_type", []),
                        "address": feature.get("properties", {}).get("address"),
                        "bbox": feature.get("bbox")
                    })
                
                return JSONResponse({
                    "query": q,
                    "results": results,
                    "total": len(results)
                })
                
    except Exception as e:
        logger.error(f"Geocoding error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/maps/poi")
async def search_poi(
    lat: float = Query(..., description="Latitude"),
    lon: float = Query(..., description="Longitude"),
    radius: int = Query(5000, ge=100, le=50000, description="Search radius in meters"),
    category: str = Query("restaurant", description="POI category"),
    limit: int = Query(1000, ge=1, le=1000, description="Max results"),
    name: str = Query(None, description="Search by POI name (optional)")
):
    """POI Search: Find nearby places using Overpass + Nominatim (RACE - fastest wins)"""
    
    # Generate cache key
    cache_key = f"{lat:.4f},{lon:.4f},{radius},{category},{name}"
    
    # Shared cache: same area (~100 m) + category answers instantly for a week.
    from lib import cache as _cache
    shared_key = _cache.make_key("poi", f"{lat:.3f}", f"{lon:.3f}", radius, category, (name or "").lower(), limit)
    hit = await _cache.get("poi", shared_key)
    if hit and hit["age"] < 7 * 86400:
        return JSONResponse(hit["data"])
    if cache_key in _poi_cache:
        return JSONResponse(_poi_cache[cache_key])
    
    # Race both APIs - first one to respond wins
    async def fetch_overpass():
        """Fetch from Overpass API"""
        try:
            print(f"[POI Race] Starting Overpass...")
            result = await _search_overpass(lat, lon, radius, category, limit, name)
            print(f"[POI Race] Overpass finished: {len(result)} results")
            return ("overpass", result)
        except Exception as e:
            print(f"[POI Race] Overpass failed: {e}")
            return ("overpass", None)
    
    async def fetch_nominatim():
        """Fetch from Nominatim API"""
        try:
            print(f"[POI Race] Starting Nominatim...")
            result = await _search_nominatim(lat, lon, radius, category, limit, name)
            print(f"[POI Race] Nominatim finished: {len(result)} results")
            return ("nominatim", result)
        except Exception as e:
            print(f"[POI Race] Nominatim failed: {e}")
            return ("nominatim", None)
    
    # Start both tasks in parallel
    tasks = [
        asyncio.create_task(fetch_overpass()),
        asyncio.create_task(fetch_nominatim())
    ]
    
    # Wait for FIRST successful result
    results = []
    winner = None
    
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        
        # Get first completed result
        for task in done:
            source, data = await task
            if data is not None and len(data) > 0:
                winner = source
                results = data
                print(f"[POI Race] WINNER: {source} ({len(data)} results)")
                # Cancel remaining tasks
                for p in pending:
                    p.cancel()
                break
        
        # If first one failed, wait for second
        if not results and pending:
            for task in pending:
                try:
                    source, data = await task
                    if data is not None and len(data) > 0:
                        winner = source
                        results = data
                        print(f"[POI Race] FALLBACK WINNER: {source} ({len(data)} results)")
                        break
                except:
                    pass
    
    except Exception as e:
        print(f"[POI Race] Error: {e}")
    
    # Format response
    response_data = {
        "query": {"lat": lat, "lon": lon, "radius": radius, "category": category, "name": name},
        "results": results,
        "total": len(results),
        "source": winner or "none"
    }
    
    # Cache the result
    if results:
        if len(_poi_cache) >= _poi_cache_max_size:
            _poi_cache.pop(next(iter(_poi_cache)))
        _poi_cache[cache_key] = response_data
        asyncio.create_task(_cache.put("poi", shared_key, f"{category}:{name or ''}", response_data, quality=len(results)))
    
    return JSONResponse(response_data)
    
    # Map categories to OSM tags
    category_map = {
        "restaurant": "amenity=restaurant",
        "cafe": "amenity=cafe",
        "hotel": "tourism=hotel",
        "hospital": "amenity=hospital",
        "pharmacy": "amenity=pharmacy",
        "bank": "amenity=bank",
        "atm": "amenity=atm",
        "bar": "amenity=bar",
        "fast_food": "amenity=fast_food",
        "fuel": "amenity=fuel",
        "parking": "amenity=parking",
        "supermarket": "shop=supermarket",
        "cinema": "amenity=cinema",
        "museum": "tourism=museum",
        "park": "leisure=park",
    }
    
    osm_tag = category_map.get(category, "amenity=restaurant")
    tag_key, tag_value = osm_tag.split("=")


async def _search_overpass(lat, lon, radius, category, limit, name):
    """Search POI using Overpass API"""
    # Map categories to OSM tags
    category_map = {
        "restaurant": "amenity=restaurant",
        "cafe": "amenity=cafe",
        "hotel": "tourism=hotel",
        "hospital": "amenity=hospital",
        "pharmacy": "amenity=pharmacy",
        "bank": "amenity=bank",
        "atm": "amenity=atm",
        "bar": "amenity=bar",
        "fast_food": "amenity=fast_food",
        "fuel": "amenity=fuel",
        "parking": "amenity=parking",
        "supermarket": "shop=supermarket",
        "cinema": "amenity=cinema",
        "museum": "tourism=museum",
        "park": "leisure=park",
    }
    
    osm_tag = category_map.get(category, "amenity=restaurant")
    tag_key, tag_value = osm_tag.split("=")
    
    try:
        # Build Overpass QL query with adaptive radius
        # For name search, use larger radius; for category-only, use smaller radius
        effective_radius = min(radius, 10000 if name else 5000)  # Max 10km for name, 5km for category
        
        # `out center` returns one point per building instead of every node of its
        # outline: the response is ~10x smaller and the servers answer much faster.
        name_filter = f'["name"~"{_ql_escape(name)}",i]' if name else ""
        overpass_query = (f'[out:json][timeout:5];(node["{tag_key}"="{tag_value}"]{name_filter}(around:{effective_radius},{lat},{lon});'
                          f'way["{tag_key}"="{tag_value}"]{name_filter}(around:{effective_radius},{lat},{lon}););out center qt {max(50, min(limit, 500))};')
        
        logger.info(f"[POI Overpass] Searching: {category} near ({lat}, {lon}) radius={effective_radius}m (requested={radius})")
        print(f"[POI Overpass] Searching: {category} near ({lat}, {lon}) radius={effective_radius}m")
        
        # Try ALL Overpass servers in PARALLEL - first to respond wins
        async def try_overpass_server(url):
            try:
                r = await _http().post(url, data={"data": overpass_query}, timeout=5.0)
                if r.status_code != 200:
                    return None
                data = r.json()
                # Ways come back with a "center": treat them like nodes downstream.
                for el in data.get("elements", []):
                    if el.get("type") == "way" and "center" in el:
                        el["lat"], el["lon"] = el["center"]["lat"], el["center"]["lon"]
                        el["type"] = "node"
                return data
            except Exception as e:
                print(f"[POI Overpass] Failed {url}: {e}")
                return None

        # Start all servers in parallel
        tasks = [asyncio.create_task(try_overpass_server(url)) for url in OVERPASS_URLS]
        
        # Wait for first successful result
        data = None
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        
        for task in done:
            result = await task
            if result and 'elements' in result:
                data = result
                print(f"[POI Overpass] WINNER found, canceling {len(pending)} pending requests")
                # Cancel remaining tasks
                for p in pending:
                    p.cancel()
                break
        
        # If first one failed, wait for others
        if not data and pending:
            for task in pending:
                try:
                    result = await task
                    if result and 'elements' in result:
                        data = result
                        break
                except:
                    pass
        
        if not data:
            logger.error(f"[POI Overpass] All servers failed")
            return None
        elements = data.get("elements", [])
        logger.info(f"[POI Overpass] Returned {len(elements)} elements")
        print(f"[POI Overpass] Returned {len(elements)} elements")
        
        # Debug: Count element types
        nodes_with_tags = sum(1 for e in elements if e.get('type') == 'node' and 'tags' in e)
        ways_with_tags = sum(1 for e in elements if e.get('type') == 'way' and 'tags' in e)
        geometry_nodes = sum(1 for e in elements if e.get('type') == 'node' and 'tags' not in e)
        print(f"[POI Overpass] POI nodes: {nodes_with_tags}, POI ways: {ways_with_tags}, geometry: {geometry_nodes}")
        
        results = []
        seen_ids = set()
        
        print(f"[POI Overpass] Starting processing...")
        
        # Process nodes and ways
        way_nodes = {}  # Store way node coordinates
        for element in elements:
            if element["type"] == "node" and "tags" not in element:
                # This is a way node (geometry), store for later
                way_nodes[element["id"]] = (element.get("lat"), element.get("lon"))
        
        print(f"[POI Overpass] Stored {len(way_nodes)} geometry nodes")
        
        processed_count = 0
        for element in elements:
            if "tags" not in element:
                continue  # Skip geometry nodes
            
            processed_count += 1
            if processed_count <= 3:
                print(f"[POI Overpass] Processing element {processed_count}: type={element.get('type')}, name={element.get('tags', {}).get('name', 'N/A')}")
            
            tags = element["tags"]
            osm_id = element["id"]
            
            # Skip if we've already added this POI
            if osm_id in seen_ids:
                continue
            
            # Get coordinates
            poi_lat = None
            poi_lon = None
            
            if element["type"] == "node":
                poi_lat = element.get("lat")
                poi_lon = element.get("lon")
            elif element["type"] == "way":
                # For ways, use center of first node
                nodes = element.get("nodes", [])
                if nodes and nodes[0] in way_nodes:
                    poi_lat, poi_lon = way_nodes[nodes[0]]
            
            if not poi_lat or not poi_lon:
                continue
            
            # Calculate distance from search center
            from math import radians, cos, sin, asin, sqrt
            lon1, lat1, lon2, lat2 = map(radians, [lon, lat, poi_lon, poi_lat])
            dlon = lon2 - lon1
            dlat = lat2 - lat1
            a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
            c = 2 * asin(sqrt(a))
            distance = c * 6371000  # Earth radius in meters
            
            # Get POI name first
            poi_name = tags.get("name", tags.get("brand", "Unnamed"))
            
            # Filter by name if provided (NO radius check when name is provided)
            if name:
                # Partial match - "midyeci" should match "Midyeci Ahmet"
                name_lower = name.lower()
                poi_name_lower = poi_name.lower()
                
                # Check if any word in query matches any word in POI name
                query_words = name_lower.split()
                poi_words = poi_name_lower.split()
                
                matched = False
                for q_word in query_words:
                    for p_word in poi_words:
                        if q_word in p_word or p_word in q_word:
                            matched = True
                            break
                    if matched:
                        break
                
                if not matched:
                    if processed_count <= 5:
                        print(f"[POI Overpass] Skipping {poi_name} - name doesn't match '{name}'")
                    continue
                # Name matches, skip radius check
            else:
                # Only check radius when NO name query
                if distance > radius:
                    if processed_count <= 5:
                        print(f"[POI Overpass] Skipping {poi_name} - too far ({distance:.0f}m > {radius}m)")
                    continue
            
            # Extract relevant info
            address_parts = []
            if tags.get("addr:street"):
                address_parts.append(tags["addr:street"])
            if tags.get("addr:housenumber"):
                address_parts.append(tags["addr:housenumber"])
            
            address = " ".join(address_parts) if address_parts else ""
            city = tags.get("addr:city", "")
            
            # Get image URL from multiple sources
            image_url = None
            
            # 1. Direct image URL from OSM
            if tags.get("image"):
                image_url = tags["image"]
            
            # 2. Wikimedia Commons - real photos
            elif tags.get("wikimedia_commons"):
                wm = tags["wikimedia_commons"]
                if wm.startswith("File:"):
                    wm = wm[5:].replace(" ", "_")
                else:
                    wm = wm.replace(" ", "_")
                # Use larger resolution for better quality
                image_url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{wm}?width=600"
            
            # 3. Wikipedia - try to fetch main image from Wikipedia page
            elif tags.get("wikipedia"):
                # Wikipedia format: "en:Hagia_Sophia" or "tr:Ayasofya"
                wiki = tags["wikipedia"]
                if ":" in wiki:
                    lang, article = wiki.split(":", 1)
                    article = article.replace(" ", "_")
                    # Use Wikipedia REST API to get page image
                    # For now, construct a simple image search URL
                    # Better: Use Wikipedia API, but requires async call
                    # Fallback to Wikimedia search
                    image_url = f"https://en.wikipedia.org/wiki/Special:FilePath/{article}"
            
            # 4. Brand/chain logos - use OSM image
            elif tags.get("brand:wikidata"):
                # Could fetch from Wikidata, but skipping for performance
                pass
            
            # 5. LAST RESORT: Use Mapbox satellite image (not street view)
            if not image_url:
                # Use satellite style to show actual building/area from above
                image_url = f"https://api.mapbox.com/styles/v1/mapbox/satellite-v9/static/{poi_lon},{poi_lat},17,0/600x400@2x?access_token={os.getenv('MAPBOX_ACCESS_TOKEN', '')}"
            
            results.append({
                "id": len(results) + 1,
                "name": poi_name,
                "category": category,
                "coordinates": {"lat": poi_lat, "lng": poi_lon},
                "address": address,
                "city": city,
                "phone": tags.get("phone", tags.get("contact:phone")),
                "website": tags.get("website", tags.get("contact:website")),
                "opening_hours": tags.get("opening_hours"),
                "cuisine": tags.get("cuisine"),
                "description": tags.get("description"),
                "image": image_url,
                "distance": int(distance),  # Add distance in meters
            })
            
            seen_ids.add(osm_id)
            
            # Limit results
            if len(results) >= limit:
                print(f"[POI Overpass] Reached limit of {limit}")
                break
        
        print(f"[POI Overpass] Processed {processed_count} elements, found {len(results)} valid results")
        
        # Sort by distance (closest first)
        results.sort(key=lambda x: x.get("distance", 999999))
        
        logger.info(f"[POI Overpass] Returning {len(results)} results")
        print(f"[POI Overpass] Returning {len(results)} results")
        
        return results
                
    except asyncio.TimeoutError:
        logger.error(f"POI Overpass timeout")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"POI Overpass JSON parse error: {e}")
        return None
    except Exception as e:
        logger.error(f"POI Overpass search error: {e}")
        return None


async def _search_nominatim(lat, lon, radius, category, limit, name):
    """Search POI using Nominatim API"""
    
    # Map categories to Nominatim types
    category_map = {
        "restaurant": "restaurant",
        "cafe": "cafe",
        "hotel": "hotel",
        "hospital": "hospital",
        "pharmacy": "pharmacy",
        "bank": "bank",
        "atm": "atm",
        "bar": "bar",
        "fast_food": "fast_food",
        "fuel": "fuel",
        "parking": "parking",
        "supermarket": "supermarket",
        "cinema": "cinema",
        "museum": "museum",
        "park": "park",
    }
    
    nom_type = category_map.get(category, "restaurant")
    
    try:
        # Build Nominatim query
        # Use reverse geocoding with amenity filter
        url = "https://nominatim.openstreetmap.org/search"
        
        # Calculate bounding box from radius
        # Rough approximation: 1 degree ≈ 111km
        lat_offset = (radius / 1000) / 111
        lon_offset = (radius / 1000) / (111 * abs(math.cos(math.radians(lat))))
        
        params = {
            "format": "json",
            "limit": min(limit, 100),  # Nominatim max is 100
            "viewbox": f"{lon-lon_offset},{lat+lat_offset},{lon+lon_offset},{lat-lat_offset}",
            "bounded": 1,
            "addressdetails": 1,
            "extratags": 1,
        }
        
        # Add query
        if name:
            params["q"] = f"{name} {nom_type}"
        else:
            params["q"] = nom_type
        
        headers = {
            "User-Agent": "RoverSearch/1.0"  # Required by Nominatim
        }
        
        print(f"[POI Nominatim] Searching: {nom_type} near ({lat}, {lon}) radius={radius}m")
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status != 200:
                    print(f"[POI Nominatim] Status {resp.status}")
                    return None
                
                data = await resp.json()
                print(f"[POI Nominatim] Returned {len(data)} elements")
                
                results = []
                for i, item in enumerate(data):
                    # Skip None or invalid items
                    if not item or not isinstance(item, dict):
                        continue
                    
                    # Skip items without coordinates
                    if 'lat' not in item or 'lon' not in item:
                        continue
                    
                    # Calculate distance
                    from math import radians, cos, sin, asin, sqrt
                    lon1, lat1, lon2, lat2 = map(radians, [lon, lat, float(item['lon']), float(item['lat'])])
                    dlon = lon2 - lon1
                    dlat = lat2 - lat1
                    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
                    c = 2 * asin(sqrt(a))
                    distance = c * 6371000
                    
                    # Filter by name if provided
                    poi_name = item.get('display_name', 'Unnamed').split(',')[0]
                    if name:
                        if name.lower() not in poi_name.lower():
                            continue
                    
                    # Get image from extratags
                    image_url = None
                    extratags = item.get('extratags') or {}
                    if extratags.get('image'):
                        image_url = extratags['image']
                    elif extratags.get('wikimedia_commons'):
                        wm = extratags['wikimedia_commons']
                        if wm.startswith('File:'):
                            wm = wm[5:].replace(' ', '_')
                        image_url = f"https://commons.wikimedia.org/wiki/Special:FilePath/{wm}?width=600"
                    
                    # Fallback: satellite image
                    if not image_url:
                        image_url = f"https://api.mapbox.com/styles/v1/mapbox/satellite-v9/static/{item['lon']},{item['lat']},17,0/600x400@2x?access_token={os.getenv('MAPBOX_ACCESS_TOKEN', '')}"
                    
                    results.append({
                        "id": i + 1,
                        "name": poi_name,
                        "category": category,
                        "coordinates": {"lat": float(item['lat']), "lng": float(item['lon'])},
                        "address": (item.get('address') or {}).get('road', ''),
                        "city": (item.get('address') or {}).get('city', ''),
                        "phone": extratags.get('phone'),
                        "website": extratags.get('website'),
                        "opening_hours": extratags.get('opening_hours'),
                        "cuisine": extratags.get('cuisine'),
                        "description": None,
                        "image": image_url,
                        "distance": int(distance),
                    })
                    
                    if len(results) >= limit:
                        break
                
                # Sort by distance
                results.sort(key=lambda x: x.get("distance", 999999))
                print(f"[POI Nominatim] Returning {len(results)} results")
                
                return results
    
    except Exception as e:
        logger.error(f"POI Nominatim error: {e}")
        print(f"[POI Nominatim] Error: {e}")
        return None


@router.get("/maps/reverse-geocode")
async def reverse_geocode(
    lat: float = Query(..., description="Latitude"),
    lon: float = Query(..., description="Longitude"),
    language: str = Query("en", description="Response language")
):
    """
    Reverse Geocoding: Convert coordinates to address using Mapbox
    """
    if not MAPBOX_TOKEN:
        raise HTTPException(status_code=500, detail="Mapbox token not configured")
    
    try:
        url = f"{MAPBOX_GEOCODING_URL}/{lon},{lat}.json"
        params = {
            "access_token": MAPBOX_TOKEN,
            "language": language
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params) as resp:
                if resp.status != 200:
                    raise HTTPException(status_code=resp.status, detail="Mapbox API error")
                
                data = await resp.json()
                
                if not data.get("features"):
                    return JSONResponse({"address": None})
                
                feature = data["features"][0]
                
                return JSONResponse({
                    "address": feature.get("place_name"),
                    "type": feature.get("place_type", []),
                    "coordinates": {
                        "lat": lat,
                        "lng": lon
                    }
                })
                
    except Exception as e:
        logger.error(f"Reverse geocoding error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
