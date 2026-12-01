from typing import List, Optional
from pydantic import BaseModel

class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str
    score: float
    sources: List[str] = []
    date: Optional[str] = None
    sitelinks: List[dict] = []
    favicon: Optional[str] = None
    thumbnail: Optional[str] = None   # a real picture of the page (not a logo), shown next to it
    video: Optional[dict] = None      # {duration, views, publisher, date, platform} for video pages
    sections: List[dict] = []         # [{title, anchor}] pills under a Wikipedia result

class ImageResult(BaseModel):
    url: str
    alt: str
    page_url: str
    page_title: str
    is_adult: bool = False
    thumbnail_url: Optional[str] = None
    source: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None

class VideoResult(BaseModel):
    url: str
    title: str
    thumbnail_url: Optional[str] = None
    page_url: str
    duration: Optional[str] = None
    publisher: Optional[str] = None
    date: Optional[str] = None
    views: Optional[int] = None
    source: Optional[str] = None

class NewsResult(BaseModel):
    title: str
    url: str
    snippet: str
    date: str
    source: str
    thumbnail: Optional[str] = None

class KnowledgePanel(BaseModel):
    title: str
    description: str
    image_url: Optional[str] = None
    url: str
    facts: Optional[dict] = None
    subtitle: Optional[str] = None
    lang: Optional[str] = None
    images: List[str] = []
    human: bool = False
    profiles: List[dict] = []      # [{name, url}] from Wikidata
    related: List[dict] = []       # [{title, image, year, description}]
    related_kind: Optional[str] = None  # "series" | "people" | "related"
    books: List[dict] = []         # [{title, year, cover}]
    related_types: List[str] = []
    tiles: List[dict] = []         # collage: [{kind: photo|video|post, src, source, ...}]
    music: bool = False
    listen: List[dict] = []        # [{name, url}] Spotify, Deezer, YouTube Music ...
    songs: List[dict] = []         # [{title, album, year, cover, url}]
    events: List[dict] = []        # [{title, start, when, venue, city, link, tickets}]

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
    metasearch: Optional[bool] = None
    metasearch_debug: Optional[str] = None
    cached: bool = False
    has_more: bool = False
    related_searches: List[str] = []
    people_also_ask: List[dict] = []
    discussions: List[dict] = []
    knowledge_graph: Optional[dict] = None
    answer_box: Optional[dict] = None
    knowledge: Optional[KnowledgePanel] = None
    featured: Optional[dict] = None
    images_strip: List[dict] = []   # "Images" row inside All results (visual queries only)
    videos_strip: List[dict] = []   # "Videos" row inside All results (video queries only)
    top_news: List[dict] = []       # recent news about the query (only when there is some)
    safety: Optional[str] = None  # "safe" / "unsafe": may an automatic AI summary be shown?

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
    snippet: str = ""
    score: float = 0.0
    domain: str = ""
    price: Optional[float] = None
    price_text: str = ""
    old_price_text: str = ""
    image: str = ""
    store: str = ""
    rating: Optional[float] = None
    reviews: Optional[int] = None
    delivery: str = ""

class ShoppingSearchResponse(BaseModel):
    query: str
    results: List[ShoppingResult]
    total_results: int
    took_ms: float

class SpellCheckResponse(BaseModel):
    original_query: str
    correction: Optional[str] = None
