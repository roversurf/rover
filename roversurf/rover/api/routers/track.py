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

class AIReportRequest(BaseModel):
    url: str
    action: str  # "report" or "undo"

@router.post("/ai-report")
async def report_ai(req: AIReportRequest):
    if not req.url:
        raise HTTPException(status_code=400, detail="Missing url")
        
    try:
        pool = await Database.get_pool()
        async with pool.acquire() as connection:
            if req.action == "report":
                await connection.execute(
                    """
                    INSERT INTO ai_reports (url, report_count) 
                    VALUES ($1, 1) 
                    ON CONFLICT (url) 
                    DO UPDATE SET report_count = ai_reports.report_count + 1
                    """,
                    req.url.strip()
                )
            elif req.action == "undo":
                await connection.execute(
                    """
                    UPDATE ai_reports 
                    SET report_count = GREATEST(0, report_count - 1) 
                    WHERE url = $1
                    """,
                    req.url.strip()
                )
                
            row = await connection.fetchrow("SELECT report_count FROM ai_reports WHERE url = $1", req.url.strip())
            count = row["report_count"] if row else 0
            
        return {"status": "success", "report_count": count}
    except Exception as e:
        print(f"[TRACK] Error logging AI report: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@router.get("/ai-report")
async def get_report_count(url: str):
    if not url:
        raise HTTPException(status_code=400, detail="Missing url")
    try:
        pool = await Database.get_pool()
        async with pool.acquire() as connection:
            row = await connection.fetchrow("SELECT report_count FROM ai_reports WHERE url = $1", url.strip())
            count = row["report_count"] if row else 0
        return {"status": "success", "report_count": count}
    except Exception as e:
        print(f"[TRACK] Error getting AI report count: {e}")
        return {"status": "success", "report_count": 0}


