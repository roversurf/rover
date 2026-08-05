import os
import logging
from elasticsearch import AsyncElasticsearch
from dotenv import load_dotenv

load_dotenv()

ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL", "https://127.0.0.1:9200")
ES_USER = os.getenv("ES_USER", "elastic")
ES_PASSWORD = os.getenv("ES_PASSWORD")

# Index name
INDEX_NAME = "pages"

# Dictionary mapping event loops to their clients
_clients = {}


def get_es_client() -> AsyncElasticsearch:
    import asyncio
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop not in _clients:
        import elasticsearch._async.client._base
        elasticsearch._async.client._base._COMPAT_MIMETYPE_SUB = r"application/vnd.elasticsearch+\g<1>; compatible-with=8"
        _clients[loop] = AsyncElasticsearch(
            ELASTICSEARCH_URL,
            basic_auth=(ES_USER, ES_PASSWORD) if ES_PASSWORD else None,
            verify_certs=False,
            ssl_show_warn=False,
            request_timeout=10,
            max_retries=3,
            retry_on_timeout=True,
            connections_per_node=10,
        )
    return _clients[loop]


async def close_es_client():
    for client in _clients.values():
        await client.close()
    _clients.clear()


INDEX_SETTINGS = {
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
        "analysis": {
            "analyzer": {
                "asancar_analyzer": {
                    "type": "custom",
                    "tokenizer": "standard",
                    "filter": ["lowercase", "stop", "snowball"],
                }
            }
        },
    },
    "mappings": {
        "properties": {
            "url":          {"type": "keyword"},
            "title":        {"type": "text", "analyzer": "asancar_analyzer", "fields": {"raw": {"type": "keyword"}}},
            "description":  {"type": "text", "analyzer": "asancar_analyzer"},
            "content":      {"type": "text", "analyzer": "asancar_analyzer"},
            "domain":       {"type": "keyword"},
            "crawled_at":   {"type": "date"},
            "http_status":  {"type": "integer"},
            "price":        {"type": "float"},
            "language":     {"type": "keyword"},
            "other_engine": {"type": "keyword"},
        }
    },
}


async def ensure_index():
    """Create the pages index if it doesn't exist."""
    es = get_es_client()
    if not await es.indices.exists(index=INDEX_NAME):
        await es.indices.create(index=INDEX_NAME, body=INDEX_SETTINGS)
        print(f"[ES] Created index '{INDEX_NAME}'")
    else:
        print(f"[ES] Index '{INDEX_NAME}' already exists")


async def index_page(page_id: int, url: str, title: str, description: str, content: str, crawled_at=None, http_status: int = 200, price: float = None, other_engine: str = None):
    """Index or update a single page document in ES."""
    from urllib.parse import urlparse
    es = get_es_client()
    domain = urlparse(url).netloc.replace("www.", "")
    doc = {
        "url": url,
        "title": title or "",
        "description": description or "",
        "content": content or "",
        "domain": domain,
        "crawled_at": crawled_at.isoformat() if crawled_at else None,
        "http_status": http_status,
        "price": price,
        "other_engine": other_engine,
    }
    await es.index(index=INDEX_NAME, id=str(page_id), document=doc)


async def bulk_index_pages(pages: list[dict]):
    """Bulk index multiple page documents to ES in one request.
    Each page dict should have: page_id, url, title, description, content, crawled_at, http_status, price, other_engine
    """
    if not pages:
        return
    from urllib.parse import urlparse
    es = get_es_client()
    
    actions = []
    for p in pages:
        domain = urlparse(p["url"]).netloc.replace("www.", "")
        actions.append({"index": {"_index": INDEX_NAME, "_id": str(p["page_id"])}})
        actions.append({
            "url": p["url"],
            "title": p.get("title") or "",
            "description": p.get("description") or "",
            "content": p.get("content") or "",
            "domain": domain,
            "crawled_at": p["crawled_at"].isoformat() if p.get("crawled_at") else None,
            "http_status": p.get("http_status", 200),
            "price": p.get("price"),
            "other_engine": p.get("other_engine"),
        })
    
    try:
        resp = await es.bulk(body=actions, refresh=False, request_timeout=10)
        if resp.get("errors"):
            error_count = sum(1 for item in resp["items"] if "error" in item.get("index", {}))
            logging.getLogger(__name__).warning(f"ES bulk: {error_count}/{len(pages)} errors")
    except Exception as e:
        logging.getLogger(__name__).error(f"ES bulk index failed: {e}")


async def search_pages(query: str, offset: int = 0, size: int = 20, date_filter: str | None = None, from_date: str | None = None, to_date: str | None = None, mode: str | None = None, extra_filters: list | None = None, sort_by: str | None = None, region: str | None = None, language: str | None = None, boost_urls: list[str] | None = None) -> dict:
    """
    Full-text search with enhanced BM25 scoring + recency boost.
    Returns {"hits": [...], "total": int}
    """
    es = get_es_client()

    if mode == "verbatim":
        # Strict exact term matching, disable fuzziness and partial matches
        must = {
            "bool": {
                "must": [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title", "description", "content"],
                            "type": "cross_fields",
                            "operator": "and",
                            "boost": 100,
                        }
                    }
                ]
            }
        }
    else:
        # Normal smart/fuzzy scoring
        must = {
            "bool": {
                "should": [
                    {
                        "match_phrase": {
                            "title": {
                                "query": query,
                                "boost": 100,
                            }
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^10", "description^5"],
                            "type": "most_fields",
                            "operator": "and",
                            "boost": 50,
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^10", "description^5", "content^2"],
                            "type": "most_fields",
                            "boost": 50,
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^4", "description^2", "content"],
                            "type": "best_fields",
                            "fuzziness": "AUTO",
                            "boost": 1,
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^3", "description^2"],
                            "type": "phrase",
                            "boost": 10,
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title", "description", "content"],
                            "type": "cross_fields",
                            "operator": "and",
                            "boost": 2,
                        }
                    },
                    {
                        "multi_match": {
                            "query": query,
                            "fields": ["title^2", "description"],
                            "type": "phrase_prefix",
                        }
                    },
                ],
                "minimum_should_match": 1,
            }
        }

    filters = []
    if date_filter and date_filter != "anytime":
        if date_filter == "custom":
            range_filter = {}
            if from_date:
                range_filter["gte"] = from_date
            if to_date:
                range_filter["lte"] = to_date
            if range_filter:
                filters.append({"range": {"crawled_at": range_filter}})
        else:
            date_map = {"day": "now-1d/d", "week": "now-7d/d", "month": "now-30d/d", "year": "now-365d/d"}
            if date_filter in date_map:
                filters.append({"range": {"crawled_at": {"gte": date_map[date_filter]}}})

    if extra_filters:
        filters.extend(extra_filters)
    
    if language and language.lower() not in ["all", "any"]:
        # Language filter is intentionally kept as a soft boost later
        pass

    # Sorting
    sort_clause = []
    if sort_by:
        if sort_by == "price_low":
            sort_clause = [{"price": {"order": "asc", "missing": "_last"}}]
        elif sort_by == "price_high":
            sort_clause = [{"price": {"order": "desc", "missing": "_last"}}]
        elif sort_by == "newest":
            sort_clause = [{"crawled_at": {"order": "desc", "missing": "_last"}}]

    # Build query body
    query_body = {
        "bool": {
            "must": must,
            "filter": filters,
            "should": []
        }
    }
    
    if region and region.lower() != "global":
        query_body["bool"]["should"].append({
            "constant_score": {
                "filter": {
                    "wildcard": { "domain": f"*.{region.lower()}" }
                },
                "boost": 20.0
            }
        })

    if language and language.lower() not in ["all", "any"]:
        query_body["bool"]["should"].append({
            "term": {
                "language": {
                    "value": language.lower(),
                    "boost": 2.0
                }
            }
        })

    # Add recency boost: newer pages get a slight score boost (decay over 90 days)
    if not sort_by:
        body_query = {
            "function_score": {
                "query": query_body,
                "functions": [
                    {
                        "gauss": {
                            "crawled_at": {
                                "origin": "now",
                                "scale": "90d",
                                "offset": "7d",
                                "decay": 0.5,
                            }
                        },
                        "weight": 1.2,
                    }
                ],
                "score_mode": "multiply",
                "boost_mode": "multiply",
            }
        }
    else:
        body_query = query_body

    body = {
        "track_total_hits": True,
        "_source": ["url", "title", "description", "domain", "crawled_at", "price", "favicon_url"],
        "query": body_query,
        "highlight": {
            "fields": {
                "description": {"fragment_size": 200, "number_of_fragments": 1},
            },
            "pre_tags": [""],
            "post_tags": [""],
        },
        "from": offset,
        "size": size,
    }
    
    if sort_clause:
        body["sort"] = sort_clause

    try:
        result = await es.search(index=INDEX_NAME, body=body, request_timeout=10)
    except Exception as e:
        print(f"[ES] Search error for '{query}': {e}")
        return {"hits": [], "total": 0}

    hits = []
    for hit in result["hits"]["hits"]:
        src = hit["_source"]
        # Use highlighted snippet if available, else description
        highlight = hit.get("highlight", {})
        snippet = ""
        if "description" in highlight:
            snippet = highlight["description"][0]
        elif "content" in highlight:
            snippet = highlight["content"][0]
        else:
            snippet = src.get("description", "")

        hits.append({
            "page_id": int(hit["_id"]),
            "url": src["url"],
            "title": src.get("title", ""),
            "snippet": snippet,
            "score": hit["_score"],
            "domain": src.get("domain", ""),
            "crawled_at": src.get("crawled_at"),
            "price": src.get("price"),
        })

    total = result["hits"]["total"]
    total_count = total["value"] if isinstance(total, dict) else total

    return {"hits": hits, "total": total_count}
