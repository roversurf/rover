from typing import List, Optional
from pydantic import BaseModel

class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str
    score: float

class ImageResult(BaseModel):
    url: str
    alt: str
    page_url: str
    page_title: str
    is_adult: bool = False

class VideoResult(BaseModel):
    url: str
    title: str
    thumbnail_url: Optional[str] = None
    page_url: str
    duration: Optional[str] = None

class NewsResult(BaseModel):
    title: str
    url: str
    snippet: str
    date: str
    source: str

class KnowledgePanel(BaseModel):
    title: str
    description: str
    image_url: Optional[str] = None
    url: str
    facts: Optional[dict] = None

class SpellcheckData(BaseModel):
    correction: Optional[str] = None
    originalQuery: str
    isAutoCorrected: bool

class SearchResponse(BaseModel):
    query: str
    results: List[SearchResult]
    knowledge_panel: Optional[KnowledgePanel] = None
    spellcheck: Optional[SpellcheckData] = None
    backend_timings: Optional[dict] = None
    total_results: int
    took_ms: float

class ImageSearchResponse(BaseModel):
    query: str
    results: List[ImageResult]
    total_results: int
    took_ms: float

class VideoSearchResponse(BaseModel):
    query: str
    results: List[VideoResult]
    total_results: int
    took_ms: float

class NewsSearchResponse(BaseModel):
    query: str
    results: List[NewsResult]
    total_results: int
    took_ms: float

class ShoppingResult(BaseModel):
    title: str
    url: str
    snippet: str
    score: float
    domain: str
    price: Optional[float] = None

class ShoppingSearchResponse(BaseModel):
    query: str
    results: List[ShoppingResult]
    total_results: int
    took_ms: float

class SpellCheckResponse(BaseModel):
    original_query: str
    correction: Optional[str] = None
