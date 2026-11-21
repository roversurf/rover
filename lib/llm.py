"""
LLM router: Groq, OpenRouter (free models), Gemini, then fal.ai.

Model names are not hard-coded. Each provider's /models list is fetched and
the best available model is picked by preference, so a provider retiring a
model (like Groq dropping llama-3.3-70b-versatile) no longer breaks
Commandra: the next best model is used, then the next provider.

Keys (.env), any subset works:
  GROQ_API_KEY            (or SECONDARY_AI_API_KEY when SECONDARY_AI_URL is Groq)
  OPENROUTER_API_KEY      free models only (ids ending in ":free")
  GEMINI_API_KEY          Google AI Studio key (OpenAI-compatible endpoint)
  AI_API_KEY + AI_URL     fal.ai any-llm (legacy primary)
  LLM_ORDER=groq,gemini,openrouter,fal   optional override
"""
from __future__ import annotations

import json
import os
import re
import time
from typing import AsyncIterator

import httpx

_client: httpx.AsyncClient | None = None
_models: dict[str, tuple[float, list[str]]] = {}
_bad_models: dict[str, float] = {}
_provider_down: dict[str, float] = {}
MODELS_TTL = 6 * 3600


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0),
                                    limits=httpx.Limits(max_connections=50, max_keepalive_connections=20))
    return _client


def _groq_key() -> str:
    key = os.getenv("GROQ_API_KEY", "")
    if not key and "groq.com" in os.getenv("SECONDARY_AI_URL", ""):
        key = os.getenv("SECONDARY_AI_API_KEY", "")
    if not key and "groq.com" in os.getenv("AI_URL", ""):
        key = os.getenv("AI_API_KEY", "")
    return key


PROVIDERS = {
    "groq": {
        "base": "https://api.groq.com/openai/v1", "key": _groq_key,
        "prefer": [r"gpt-oss-120b", r"qwen3", r"llama-4", r"llama-3\.3-70b", r"gpt-oss-20b", r"llama", r"mixtral"],
        "skip": r"whisper|guard|orpheus|tts|allam|safeguard|vision|embed",
    },
    "gemini": {
        "base": "https://generativelanguage.googleapis.com/v1beta/openai", "key": lambda: os.getenv("GEMINI_API_KEY", ""),
        "prefer": [r"gemini-[\d.]+-flash$", r"gemini-[\d.]+-flash", r"gemini-[\d.]+-pro", r"gemini"],
        "skip": r"embed|image|tts|audio|live|aqa|lite-preview|vision",
    },
    "openrouter": {
        "base": "https://openrouter.ai/api/v1", "key": lambda: os.getenv("OPENROUTER_API_KEY", ""),
        "prefer": [r"deepseek.*:free", r"qwen.*:free", r"llama-3\.3-70b.*:free", r"gemma.*:free", r"mistral.*:free", r":free$"],
        "skip": r"vision|image|embed",
        "only": r":free$",
    },
}


def order() -> list[str]:
    raw = os.getenv("LLM_ORDER", "groq,gemini,openrouter,fal")
    return [p.strip() for p in raw.split(",") if p.strip()]


async def _list_models(name: str) -> list[str]:
    cached = _models.get(name)
    if cached and time.time() - cached[0] < MODELS_TTL:
        return cached[1]
    cfg = PROVIDERS[name]
    try:
        r = await _http().get(f"{cfg['base']}/models", headers={"Authorization": f"Bearer {cfg['key']()}"}, timeout=8)
        ids = [m.get("id", "") for m in r.json().get("data", [])] if r.status_code == 200 else []
    except Exception:
        ids = []
    ids = [i.removeprefix("models/") for i in ids if i and not re.search(cfg["skip"], i, re.I)]
    if cfg.get("only"):
        ids = [i for i in ids if re.search(cfg["only"], i)]
    ranked = []
    for pat in cfg["prefer"]:
        ranked += [i for i in sorted(ids) if re.search(pat, i, re.I) and i not in ranked]
    _models[name] = (time.time(), ranked)
    return ranked


async def _candidates() -> list[tuple[str, str]]:
    out = []
    for name in order():
        if _provider_down.get(name, 0) > time.time():
            continue
        if name == "fal":
            if os.getenv("AI_API_KEY") and "fal.run" in os.getenv("AI_URL", ""):
                out.append(("fal", os.getenv("AI_MODEL", "")))
            continue
        if name not in PROVIDERS or not PROVIDERS[name]["key"]():
            continue
        for m in (await _list_models(name))[:6]:
            if _bad_models.get(f"{name}:{m}", 0) < time.time():
                out.append((name, m))
    return out


def _note_failure(name: str, model: str, status: int, body: str, retry_after: str | None = None):
    if status in (401, 403):
        _provider_down[name] = time.time() + 600
    elif status == 404 or "model_not_found" in body or "decommissioned" in body:
        _bad_models[f"{name}:{model}"] = time.time() + 6 * 3600
        _models.pop(name, None)
    elif status == 429:
        # Free tiers limit each model separately: park this model until its limit
        # resets (daily limits for hours) and let the next model take over.
        wait = 60.0
        try:
            wait = float(retry_after) if retry_after else wait
        except ValueError:
            pass
        if re.search(r"per day|\bTPD\b|\bRPD\b", body, re.I):
            wait = max(wait, 3600.0)
        _bad_models[f"{name}:{model}"] = time.time() + min(wait, 24 * 3600)
    print(f"[LLM] {name}/{model} failed: {status} {body[:160]}", flush=True)


def _messages_to_prompt(messages: list[dict]) -> str:
    return "\n\n".join(f"{m['role'].upper()}: {m['content']}" if m["role"] != "system" else m["content"]
                       for m in messages)


async def _fal(messages: list[dict], temperature: float, timeout: float) -> str | None:
    key = os.getenv("AI_API_KEY", "")
    r = await _http().post(os.getenv("AI_URL"), timeout=timeout,
                           headers={"Authorization": f"Key {key}", "Content-Type": "application/json"},
                           json={"model": os.getenv("AI_MODEL", ""), "prompt": _messages_to_prompt(messages),
                                 "temperature": temperature})
    if r.status_code != 200:
        _note_failure("fal", os.getenv("AI_MODEL", ""), r.status_code, r.text)
        if r.status_code == 404:
            _provider_down["fal"] = time.time() + 3600
        return None
    return (r.json().get("output") or "").strip() or None


async def chat(messages: list[dict], temperature: float = 0.4, max_tokens: int | None = None,
               json_mode: bool = False, timeout: float = 25) -> str | None:
    """First successful completion across providers/models, or None."""
    for name, model in await _candidates():
        try:
            if name == "fal":
                out = await _fal(messages, temperature, timeout)
                if out:
                    return out
                continue
            cfg = PROVIDERS[name]
            body = {"model": model, "messages": messages, "temperature": temperature}
            if max_tokens:
                body["max_tokens"] = max_tokens
            if json_mode and name != "openrouter":
                body["response_format"] = {"type": "json_object"}
            r = await _http().post(f"{cfg['base']}/chat/completions", json=body, timeout=timeout,
                                   headers={"Authorization": f"Bearer {cfg['key']()}"})
            if r.status_code != 200:
                _note_failure(name, model, r.status_code, r.text, r.headers.get("retry-after"))
                continue
            text = (r.json().get("choices") or [{}])[0].get("message", {}).get("content") or ""
            text = _strip_thinking(text)
            if text:
                return text
        except Exception as e:
            print(f"[LLM] {name}/{model} error: {e}", flush=True)
    return None


async def stream(messages: list[dict], temperature: float = 0.6, timeout: float = 40) -> AsyncIterator[str]:
    """Token stream from the first provider that answers. Falls through on errors before the first token."""
    for name, model in await _candidates():
        if name == "fal":
            out = await _fal(messages, temperature, timeout)
            if out:
                yield out
                return
            continue
        cfg = PROVIDERS[name]
        body = {"model": model, "messages": messages, "temperature": temperature, "stream": True}
        started = False
        try:
            async with _http().stream("POST", f"{cfg['base']}/chat/completions", json=body, timeout=timeout,
                                      headers={"Authorization": f"Bearer {cfg['key']()}"}) as r:
                if r.status_code != 200:
                    _note_failure(name, model, r.status_code, (await r.aread()).decode(errors="ignore"),
                                  r.headers.get("retry-after"))
                    continue
                in_think = False
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0]["delta"]
                    except Exception:
                        continue
                    token = delta.get("content") or ""
                    # Reasoning models may stream <think>…</think> first: never show it.
                    if "<think>" in token:
                        in_think = True
                    if in_think:
                        if "</think>" in token:
                            in_think = False
                            token = token.split("</think>", 1)[1]
                        else:
                            continue
                    if token:
                        started = True
                        yield token
            if started:
                return
        except Exception as e:
            print(f"[LLM] {name}/{model} stream error: {e}", flush=True)
            if started:
                return


def _strip_thinking(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def extract_json(text: str):
    """Pull a JSON value out of a model answer (code fences, prose around it...)."""
    if not text:
        return None
    t = text.strip()
    if "```" in t:
        m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
        if m:
            t = m.group(1).strip()
    for candidate in (t, *(m.group(0) for m in re.finditer(r"(\[.*\]|\{.*\})", t, re.S))):
        try:
            return json.loads(candidate)
        except Exception:
            continue
    return None
