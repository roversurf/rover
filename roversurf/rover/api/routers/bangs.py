import json
import os
from fastapi import APIRouter, Query

router = APIRouter()

BANGS_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "bang.json")

# In-memory store
bangs_list = []
bangs_dict = {}
top_bangs = []

def load_bangs():
    global bangs_list, bangs_dict, top_bangs
    try:
        if os.path.exists(BANGS_FILE):
            with open(BANGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                
                # Sadece ai ve image en uste
                rover_bangs = [
                    {"c": "Rover", "d": "roversurf.com", "r": 999999, "s": "AI", "sc": "Search", "t": "ai", "u": "https://roversurf.com/search?q={{{s}}}&tab=ai"},
                    {"c": "Rover", "d": "roversurf.com", "r": 999998, "s": "Images", "sc": "Search", "t": "image", "u": "https://roversurf.com/search?q={{{s}}}&tab=images"},
                    
                    # Digerleri aratildiginda cikar (rank 0)
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "Images", "sc": "Search", "t": "i", "u": "https://roversurf.com/search?q={{{s}}}&tab=images"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "Videos", "sc": "Search", "t": "v", "u": "https://roversurf.com/search?q={{{s}}}&tab=videos"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "Videos", "sc": "Search", "t": "video", "u": "https://roversurf.com/search?q={{{s}}}&tab=videos"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "News", "sc": "Search", "t": "n", "u": "https://roversurf.com/search?q={{{s}}}&tab=news"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "News", "sc": "Search", "t": "news", "u": "https://roversurf.com/search?q={{{s}}}&tab=news"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "Shopping", "sc": "Search", "t": "shop", "u": "https://roversurf.com/search?q={{{s}}}&tab=shopping"},
                    {"c": "Rover", "d": "roversurf.com", "r": 0, "s": "Shopping", "sc": "Search", "t": "shopping", "u": "https://roversurf.com/search?q={{{s}}}&tab=shopping"}
                ]
                
                custom_tags = {b["t"] for b in rover_bangs}
                data = [b for b in data if b["t"] not in custom_tags]
                data.extend(rover_bangs)
                
                bangs_list = data
                
                # Create dictionary for O(1) lookup
                for b in data:
                    bangs_dict[b["t"]] = b
                    
                # Exact top 8 predefined bangs (No Wikipedia, No Google)
                top_tags = ["ai", "image", "yt", "a", "reddit", "tw", "gh", "so"]
                top_bangs = [bangs_dict[t] for t in top_tags if t in bangs_dict]
                
                # Fill remaining spots if needed (just in case) up to 8
                if len(top_bangs) < 8:
                    sorted_others = sorted([b for b in data if b["t"] not in top_tags], key=lambda x: x.get("r", 0), reverse=True)
                    top_bangs.extend(sorted_others[:8 - len(top_bangs)])
                    
                print(f"[BANGS] Loaded {len(bangs_list)} bangs into memory.")
        else:
            print(f"[BANGS] Warning: {BANGS_FILE} not found.")
    except Exception as e:
        print(f"[BANGS] Error loading bangs: {e}")

# Load on module import
load_bangs()

@router.get("/bangs/suggest")
async def suggest_bangs(q: str = Query("", max_length=50)):
    q = q.lower().strip()
    
    # If no query, return top bangs
    if not q:
        return top_bangs
        
    # If query is just "!", strip it
    if q.startswith("!"):
        q = q[1:]
        
    if not q:
        return top_bangs
        
    results = []
    # Find exact match first
    if q in bangs_dict:
        results.append(bangs_dict[q])
        
    # Find starts with
    for b in bangs_list:
        if len(results) >= 8:
            break
        if b["t"].startswith(q) and b["t"] != q:
            results.append(b)
            
    return results

@router.get("/bangs/redirect")
async def get_redirect(t: str = Query(...), q: str = Query("")):
    t = t.lower()
    if t in bangs_dict:
        bang = bangs_dict[t]
        url = bang["u"].replace("{{{s}}}", q)
        return {"url": url}
    return {"url": None}
