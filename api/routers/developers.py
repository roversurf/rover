import uuid
from fastapi import APIRouter, HTTPException, Request
from lib.db import get_db_connection
from pydantic import BaseModel
from typing import Optional

router = APIRouter()

class KeyCreate(BaseModel):
    name: Optional[str] = "Default"

@router.post("/keys")
async def create_key(data: KeyCreate):
    new_key = f"rv-{uuid.uuid4().hex}"
    async with get_db_connection() as conn:
        await conn.execute(
            "INSERT INTO api_keys (key, name) VALUES ($1, $2)",
            new_key, data.name
        )
    return {"api_key": new_key, "name": data.name}

@router.get("/keys/{key}")
async def check_key(key: str):
    async with get_db_connection() as conn:
        row = await conn.fetchrow(
            "SELECT is_active FROM api_keys WHERE key = $1",
            key
        )
    
    if not row:
        raise HTTPException(status_code=404, detail="Key not found")
    
    return {"key": key, "is_active": row["is_active"]}
