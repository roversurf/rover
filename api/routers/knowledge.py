from typing import Optional
from fastapi import APIRouter, Query
from api.models import KnowledgePanel
from api.wiki import fetch_wikipedia_summary

router = APIRouter()

@router.get("/knowledge", response_model=Optional[KnowledgePanel])
async def knowledge(q: str = Query(..., min_length=1)):
    """
    Dedicated endpoint for Wikipedia knowledge panel.
    Frontend calls this AFTER receiving search results so it never blocks search speed.
    """
    wiki_data = await fetch_wikipedia_summary(q)
    if not wiki_data:
        return None
    return KnowledgePanel(
        title=wiki_data['title'],
        description=wiki_data['extract'],
        image_url=wiki_data['thumbnail'],
        url=wiki_data['url'],
        facts=wiki_data.get('facts') or {},
        subtitle=wiki_data.get('subtitle'),
        lang=wiki_data.get('lang'),
    )
