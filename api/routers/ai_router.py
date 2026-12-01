import asyncio
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from api.ai import generate_ai_response_stream

router = APIRouter()

@router.get("/search/ai")
async def ai_search(q: str = Query(..., min_length=1), lang: str = Query(None), region: str = Query(None),
                    sources: int = Query(0), explicit: int = Query(0), ctx: str = Query(None)):
    """Commandra summary (streamed). explicit=1: the user asked Commandra directly
    (no safety gate). ctx: the search whose results to use, if not q."""
    return StreamingResponse(
        generate_ai_response_stream(q, lang, region, bool(sources), bool(explicit), ctx), 
        media_type="text/event-stream",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )

from api.ai import generate_related_questions_stream

@router.get("/search/related-questions")
async def related_questions(q: str = Query(..., min_length=1), region: str = Query(None), lang: str = Query(None)):
    """ People Also Ask: instant from cache, otherwise built in the background for the next search. """
    return StreamingResponse(
        generate_related_questions_stream(q, region, lang), 
        media_type="application/x-ndjson",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )

async def _related_fast(q: str, region: str | None):
    """Google's related searches (cached SerpAPI data), else Google/DDG autocomplete for
    "<query> " — both instant and free. The AI generator is only the last resort."""
    import json as _json
    from api.ai import _web_entry, generate_related_searches_stream
    ql = q.strip().lower()
    web = await _web_entry(q, region)
    rel = [r for r in (web or {}).get("related_searches") or [] if r and r.lower() != ql]
    if len(rel) >= 4:
        yield _json.dumps({"type": "initial", "data": rel[:8]}) + "\n"
        return
    try:
        from api.routers.utils import _get_suggest_session, _fetch_google_suggest, _fetch_ddg_suggest
        session = _get_suggest_session()
        g, d = await asyncio.wait_for(asyncio.gather(
            _fetch_google_suggest(session, ql + " "), _fetch_ddg_suggest(session, ql + " "),
            return_exceptions=True), 1.0)
        seen, out = {ql}, []
        for item in [*(g if isinstance(g, list) else []), *(d if isinstance(d, list) else [])]:
            if item and item.lower() not in seen and item.lower().startswith(ql):
                seen.add(item.lower())
                out.append(item)
        if len(out) >= 4:
            yield _json.dumps({"type": "initial", "data": out[:8]}) + "\n"
            return
    except Exception:
        pass
    async for line in generate_related_searches_stream(q):
        yield line


@router.get("/search/related-searches")
async def related_searches(q: str = Query(..., min_length=1), region: str = Query(None)):
    """ Related searches: instant from Google data / autocomplete, AI only as a fallback. """
    return StreamingResponse(
        _related_fast(q, region), 
        media_type="application/x-ndjson",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )
@router.get("/search/related-questions/expand")
async def related_questions_expand(url: str = Query(...), context: str = Query(...), q: str = Query(...)):
    """ Endpoint for generating 8 NEW questions related to a specific source """
    from api.ai import generate_recursive_questions
    questions = await generate_recursive_questions(url, context, q)
    return {"questions": questions}

@router.get("/search/related-questions/rich-answer")
async def related_questions_rich_answer(q: str = Query(..., min_length=1), lang: str = Query(None),
                                        parent: str = Query(None), region: str = Query(None)):
    """ Endpoint for generating a rich (AI Overview + 3 Sources) answer (Streaming) """
    from api.ai import generate_rich_paa_answer_stream
    return StreamingResponse(
        generate_rich_paa_answer_stream(q, lang, parent, region),
        media_type="application/x-ndjson",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )
