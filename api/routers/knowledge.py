from typing import Optional
from fastapi import APIRouter, Query
from api.models import KnowledgePanel
from api.wiki import fetch_wikipedia_summary

router = APIRouter()

@router.get("/knowledge", response_model=Optional[KnowledgePanel])
async def knowledge(q: str = Query(..., min_length=1), lang: Optional[str] = Query(None)):
    """
    Dedicated endpoint for Wikipedia knowledge panel.
    Frontend calls this AFTER receiving search results so it never blocks search speed.
    """
    wiki_data = await fetch_wikipedia_summary(q)
    if not wiki_data:
        return None
    from api.wiki import localized
    wiki_data = localized(q, wiki_data, lang)  # in the site's language when known
    return KnowledgePanel(
        title=wiki_data['title'],
        description=wiki_data['extract'],
        image_url=wiki_data['thumbnail'],
        url=wiki_data['url'],
        facts=wiki_data.get('facts') or {},
        subtitle=wiki_data.get('subtitle'),
        lang=wiki_data.get('lang'),
        human=bool(wiki_data.get('human')),
        profiles=wiki_data.get('profiles') or [],
        related=wiki_data.get('related') or [],
        related_kind=wiki_data.get('related_kind'),
        books=wiki_data.get('books') or [],
        music=bool(wiki_data.get('music')),
        listen=wiki_data.get('listen') or [],
        songs=wiki_data.get('songs') or [],
        events=wiki_data.get('events') or [],
        related_types=wiki_data.get('related_types') or [],
    )
