from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
from api.ai import generate_ai_response_stream

router = APIRouter()

@router.get("/search/ai")
async def ai_search(q: str = Query(..., min_length=1)):
    """ Endpoint for streaming Gemini AI completions """
    return StreamingResponse(
        generate_ai_response_stream(q), 
        media_type="text/event-stream",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )

from api.ai import generate_related_questions_stream

@router.get("/search/related-questions")
async def related_questions(q: str = Query(..., min_length=1)):
    """ Endpoint for generating People Also Ask questions and answers (Streaming) """
    return StreamingResponse(
        generate_related_questions_stream(q), 
        media_type="application/x-ndjson",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )

@router.get("/search/related-searches")
async def related_searches(q: str = Query(..., min_length=1)):
    """ Endpoint for generating Related Searches (Streaming) """
    from api.ai import generate_related_searches_stream
    return StreamingResponse(
        generate_related_searches_stream(q), 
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
async def related_questions_rich_answer(q: str = Query(..., min_length=1)):
    """ Endpoint for generating a rich (AI Overview + 3 Sources) answer (Streaming) """
    from api.ai import generate_rich_paa_answer_stream
    return StreamingResponse(
        generate_rich_paa_answer_stream(q),
        media_type="application/x-ndjson",
        headers={
            "X-Accel-Buffering": "no",
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
        }
    )
