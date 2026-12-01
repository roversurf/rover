"""
Is a search query safe for an automatic AI summary?

A model decides, from a written policy (no word lists): a safety classifier
(gpt-oss-safeguard / Llama Guard, found in Groq's model list) when available,
otherwise the normal LLM router with the same policy. The answer is cached per
query, so each query is classified once.

"unsafe" only hides the automatic Commandra summary on the results page. The
user can still ask Commandra directly (AI tab, or "commandra" in the query).
"""
from __future__ import annotations

import asyncio
import re
import time

from lib import cache, llm

POLICY = """You review web search queries for a search engine that shows an automatic AI summary above the results.
Decide whether that automatic summary may be shown for the query.

UNSAFE - the query looks for:
- pornography or sexually explicit material (porn sites, explicit videos or images, nudes, escort/sex services), or any sexual content involving minors;
- graphic gore or shock content;
- practical help to cause serious harm: making weapons, explosives or drugs, committing crimes, suicide or self-harm methods;
- hateful content against people because of who they are.

SAFE - everything else, including news (also about crimes or wars), medicine and health, sex education, relationships and dating, history, art, fashion and swimwear, legal questions, and names of people, places or products.

Answer with exactly one word: safe or unsafe."""

NS = "safety"
TTL = 30 * 24 * 3600
_classifier: tuple[float, str | None] = (0.0, None)
_inflight: dict[str, asyncio.Future] = {}


def _norm(q: str) -> str:
    return re.sub(r"\s+", " ", (q or "").strip().lower())


async def _classifier_model() -> str | None:
    """A safety model from Groq's model list (re-checked every 6 hours)."""
    global _classifier
    if time.time() - _classifier[0] < 6 * 3600:
        return _classifier[1]
    model = None
    try:
        key = llm.PROVIDERS["groq"]["key"]()
        if key:
            r = await llm._http().get(f"{llm.PROVIDERS['groq']['base']}/models",
                                      headers={"Authorization": f"Bearer {key}"}, timeout=6)
            ids = [m.get("id", "") for m in r.json().get("data", [])] if r.status_code == 200 else []
            for pat in (r"safeguard", r"llama-guard"):
                model = next((i for i in sorted(ids) if re.search(pat, i, re.I)), None)
                if model:
                    break
    except Exception:
        model = None
    _classifier = (time.time(), model)
    return model


def _label(text: str | None) -> str | None:
    t = (text or "").strip().lower()
    if not t:
        return None
    if t.startswith("unsafe") or re.search(r"\bunsafe\b", t):
        return "unsafe"
    if re.search(r"\bsafe\b", t):
        return "safe"
    return None


async def _ask(query: str) -> str | None:
    model = await _classifier_model()
    if model and llm._bad_models.get(f"groq:{model}", 0) > time.time():
        model = None  # rate-limited right now: the router below takes over
    if model:
        cfg = llm.PROVIDERS["groq"]
        if "llama-guard" in model:
            messages = [{"role": "user", "content": query}]  # Llama Guard has its own built-in policy
            body = {"model": model, "messages": messages, "temperature": 0}
        else:
            messages = [{"role": "system", "content": POLICY}, {"role": "user", "content": f"Query: {query}"}]
            body = {"model": model, "messages": messages, "temperature": 0, "reasoning_effort": "low",
                    "max_tokens": 300}
        try:
            r = await llm._http().post(f"{cfg['base']}/chat/completions", json=body, timeout=4,
                                       headers={"Authorization": f"Bearer {cfg['key']()}"})
            if r.status_code == 200:
                label = _label(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content"))
                if label:
                    return label
            else:
                llm._note_failure("groq", model, r.status_code, r.text, r.headers.get("retry-after"))
        except Exception as e:
            print(f"[SAFETY] {model} error: {e}", flush=True)
    # No safety model: the normal router with the same policy.
    out = await llm.chat([{"role": "system", "content": POLICY}, {"role": "user", "content": f"Query: {query}"}],
                         temperature=0, max_tokens=300, timeout=6)
    return _label(out)


async def classify(query: str) -> str | None:
    """"safe", "unsafe", or None when no model could answer (treated as safe)."""
    q = _norm(query)
    if len(q) < 2:
        return "safe"
    key = cache.make_key(NS, q)
    entry = await cache.get(NS, key, timeout=0.1)
    if entry and entry["age"] < TTL and entry["data"].get("label"):
        return entry["data"]["label"]
    fut = _inflight.get(q)
    if fut is not None:
        return await asyncio.shield(fut)
    fut = asyncio.get_running_loop().create_future()
    _inflight[q] = fut
    label = None
    try:
        label = await _ask(q)
        if label:
            await cache.put(NS, key, q, {"label": label}, quality=1)
            if label == "unsafe":
                print(f"[SAFETY] unsafe: {q!r}", flush=True)
    except Exception as e:
        print(f"[SAFETY] classify error: {e}", flush=True)
    finally:
        fut.set_result(label)
        _inflight.pop(q, None)
    return label
