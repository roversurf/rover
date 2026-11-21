import re
import time
from fastapi import APIRouter, UploadFile, File, HTTPException
from api.models import ImageResult, ImageSearchResponse
from lib.db import get_db_connection
from lib.search_engine import search_pages

router = APIRouter()

# Common image filename patterns to strip
FILENAME_NOISE = re.compile(
    r'(IMG_?\d+|DSC_?\d+|DCIM|Screenshot|Screen\s*Shot|Capture|'
    r'photo_?\d*|image_?\d*|pic_?\d*|download|untitled|'
    r'\d{4}[-_]\d{2}[-_]\d{2}|'  # dates like 2024-01-15
    r'\(\d+\)|'  # (1), (2), etc.
    r'\d{10,})',  # Unix timestamps or long digit sequences
    re.IGNORECASE
)

IMAGE_URL_BLACKLIST = [
    "spacer", "pixel", "blank", "tracking", "beacon",
    "1x1", "transparent", "sprite", "favicon",
    "widget", "loading", "spinner", "data:image",
]


def _extract_keywords_from_filename(filename: str) -> str:
    """
    Intelligently extracts search keywords from an image filename.
    'my-beautiful-sunset-photo.jpg' -> 'my beautiful sunset photo'
    'IMG_20240115_sunset_beach.png' -> 'sunset beach'
    """
    # Remove extension
    name = filename.rsplit('.', 1)[0] if '.' in filename else filename
    
    # Replace separators with spaces
    name = re.sub(r'[-_]+', ' ', name)
    
    # Remove common noise patterns
    name = FILENAME_NOISE.sub(' ', name)
    
    # Remove non-alphanumeric (keep unicode letters for Turkish etc.)
    name = re.sub(r'[^A-Za-z0-9\u00C0-\u024F\u0400-\u04FF\u4e00-\u9fff\s]', ' ', name)
    
    # Collapse whitespace and trim
    name = re.sub(r'\s+', ' ', name).strip()
    
    # If cleaned name is too short, return generic term
    if len(name) < 3:
        return "photo"
    
    # Keep max 6 keywords for focused search
    words = name.split()[:6]
    return ' '.join(words)


@router.post("/search/reverse-image", response_model=ImageSearchResponse)
async def reverse_image_search(
    file: UploadFile = File(...)
):
    """
    Accepts an uploaded image, extracts keywords from the filename,
    then searches for related images using those keywords across the crawled index.
    """
    start_time = time.time()

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Invalid file type. Must be an image.")

    # Read the file (needed for validation, future embedding support)
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Empty file uploaded.")

    # Extract search keywords from filename
    search_query = _extract_keywords_from_filename(file.filename or "photo")

    # Step 1: Use Elasticsearch to find relevant pages
    try:
        es_result = await search_pages(query=search_query, offset=0, size=100)
        page_ids = [hit["page_id"] for hit in es_result.get("hits", []) if hit.get("page_id")]
    except Exception as e:
        print(f"[Reverse Image] ES search failed: {e}")
        page_ids = []

    results = []
    ilike_pattern = f"%{search_query}%"

    try:
        async with get_db_connection() as conn:
            if page_ids:
                query_sql = """
                    SELECT DISTINCT ON (i.url) i.url, i.alt, i.width, i.height, i.format,
                           p.url as page_url, p.title as page_title
                    FROM images i
                    JOIN pages p ON i.page_id = p.id
                    WHERE (i.page_id = ANY($1::int[]) OR i.alt ILIKE $2 OR p.title ILIKE $2)
                    AND NOT (i.width IS NOT NULL AND i.width < 10 AND i.height IS NOT NULL AND i.height < 10)
                    AND i.format != 'ico'
                    AND i.url LIKE 'http%'
                    AND LENGTH(i.url) > 20
                    ORDER BY i.url
                    LIMIT 50
                """
                rows = await conn.fetch(query_sql, page_ids, ilike_pattern)
            else:
                query_sql = """
                    SELECT DISTINCT ON (i.url) i.url, i.alt, i.width, i.height, i.format,
                           p.url as page_url, p.title as page_title
                    FROM images i
                    JOIN pages p ON i.page_id = p.id
                    WHERE (i.alt ILIKE $1 OR p.title ILIKE $1 OR p.url ILIKE $1)
                    AND NOT (i.width IS NOT NULL AND i.width < 10 AND i.height IS NOT NULL AND i.height < 10)
                    AND i.format != 'ico'
                    AND i.url LIKE 'http%'
                    AND LENGTH(i.url) > 20
                    ORDER BY i.url
                    LIMIT 50
                """
                rows = await conn.fetch(query_sql, ilike_pattern)

            for row in rows:
                url = row['url']
                url_lower = url.lower()
                if any(bl in url_lower for bl in IMAGE_URL_BLACKLIST):
                    continue
                results.append(ImageResult(
                    url=url,
                    alt=row['alt'] or "",
                    page_url=row['page_url'],
                    page_title=row['page_title'] or ""
                ))
                if len(results) >= 30:
                    break
    except Exception as e:
        print(f"[Reverse Image] DB query error: {e}")

    took = (time.time() - start_time) * 1000
    return ImageSearchResponse(
        query=search_query,
        results=results,
        total_results=len(results),
        took_ms=round(took, 2)
    )

