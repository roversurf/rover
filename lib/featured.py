"""
Featured snippet: one paragraph from a top result that directly answers a
question-like query, shown above the results with its source link.

Built in the background after a search (it fetches a page, which takes
0.3-1 s) and stored in the cached search entry, so it appears instantly,
without moving the page, from the next search on. Google's own answer box
(SerpAPI) is used instead when the entry has one.
"""
from __future__ import annotations

import asyncio
import re

import httpx

QUESTION = re.compile(
    r"(\?$|^(ne|neden|nasıl|nasil|niçin|kim|kimdir|nerede|ne zaman|kaç|hangi)\b|\b(nedir|kimdir|nasıl yapılır|"
    r"ne demek|ne zaman|kaç yaşında|neden|nerede|anlamı)\b|^(what|why|how|who|when|where|which|is|are|can|does|do)\b|"
    r"\b(meaning|definition)\b)", re.I)
SKIP_HOSTS = ("youtube.com", "youtu.be", "instagram.com", "facebook.com", "x.com", "twitter.com", "tiktok.com",
              "pinterest.", "amazon.", "trendyol.", "hepsiburada.", "reddit.com")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

_building: set[str] = set()
_client: httpx.AsyncClient | None = None


def wants_snippet(q: str) -> bool:
    return bool(QUESTION.search((q or "").strip())) and len(q) <= 160


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.5), follow_redirects=True,
                                    headers={"User-Agent": UA, "Accept-Language": "tr,en;q=0.8"},
                                    limits=httpx.Limits(max_connections=30))
    return _client


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"\w+", (t or "").lower()) if len(w) > 2}


_QWORDS = {"what", "why", "how", "who", "when", "where", "which", "nedir", "neden", "nasıl", "nasil", "kimdir",
           "nerede", "zaman", "kaç", "hangi", "does", "are", "the", "bir", "ile"}


def _best_paragraph(html: str, query: str) -> str | None:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for bad in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        bad.decompose()
    qw = _words(query) - _QWORDS
    if not qw:
        return None
    best, best_score = None, 0.0
    for i, p in enumerate(soup.find_all("p")[:80]):
        text = re.sub(r"\s+", " ", p.get_text(" ", strip=True))
        if not (90 <= len(text) <= 700) or text.count("|") > 2 or "cookie" in text.lower():
            continue
        hit = len(qw & _words(text)) / len(qw)
        score = hit * (1.0 - min(i, 40) / 100)   # earlier paragraphs are usually the definition
        if score > best_score:
            best, best_score = text, score
    if not best or best_score < 0.5:
        return None
    if len(best) > 420:  # cut at a sentence end
        cut = best[:420]
        m = re.search(r"^(.*[.!?])\s", cut)
        best = (m.group(1) if m and len(m.group(1)) > 150 else cut.rsplit(" ", 1)[0] + "…")
    return best


async def build(query: str, results: list[dict]) -> dict | None:
    """Try the top few results; first good paragraph wins."""
    for r in [r for r in results[:5] if not any(h in r.get("url", "") for h in SKIP_HOSTS)][:3]:
        try:
            resp = await _http().get(r["url"])
            if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
                continue
            text = await asyncio.to_thread(_best_paragraph, resp.text[:600_000], query)
        except Exception:
            continue
        if text:
            return {"text": text, "url": r["url"], "title": r.get("title", ""), "source": "page"}
    return None


def from_answer_box(ab: dict | None) -> dict | None:
    """Google's answer box (SerpAPI) as a featured snippet."""
    if not ab:
        return None
    text = ab.get("snippet") or ab.get("answer")
    if not text or not ab.get("url"):
        return None
    return {"text": text, "url": ab["url"], "title": ab.get("title") or "", "source": "google"}
