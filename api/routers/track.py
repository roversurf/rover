from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Optional
from lib.db import Database

router = APIRouter()

class TrackRequest(BaseModel):
    query: str
    url: str
    region: Optional[str] = "global"
    type: str # "click"

@router.post("/track")
async def track_click(req: TrackRequest, request: Request):
    """
    Log a search result click for collaborative learning.
    """
    if req.type != "click":
        return {"status": "ignored"}
        
    if not req.query or not req.url:
        raise HTTPException(status_code=400, detail="Missing query or url")

    try:
        pool = await Database.get_pool()
        async with pool.acquire() as connection:
            await connection.execute(
                "INSERT INTO click_logs (query, url, region) VALUES ($1, $2, $3)",
                req.query.lower().strip(),
                req.url.strip(),
                req.region.lower().strip() if req.region else "global"
            )
        return {"status": "success"}
    except Exception as e:
        print(f"[TRACK] Error logging click: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")
