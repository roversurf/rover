"""
Brave results, kept in RAM only and shared by every uvicorn worker.

Brave results must never be stored (database, Elasticsearch, disk). They may be
kept in memory for a while so repeat searches show them without a new paid call.
A per-process dict is not enough with several workers (the next request often
lands on another worker), so the shared copy lives in /dev/shm: a tmpfs, i.e.
memory, gone on reboot, never written to disk. Without /dev/shm the per-process
copy is used alone.
"""
from __future__ import annotations

import hashlib
import json
import os
import time

TTL = 3600
_DIR = os.getenv("BRAVE_MEM_DIR", "/dev/shm/rover_brave")
_SHARED = os.path.isdir(os.path.dirname(_DIR))
_local: dict[str, dict] = {}
_puts = 0


def _path(key: str) -> str:
    return os.path.join(_DIR, hashlib.sha1(key.encode()).hexdigest() + ".json")


def put(key: str, results: list, extra: dict) -> None:
    global _puts
    item = {"t": time.time(), "results": results, "extra": extra}
    _local[key] = item
    if len(_local) > 5000:
        for k in sorted(_local, key=lambda k: _local[k]["t"])[:1000]:
            _local.pop(k, None)
    if not _SHARED:
        return
    try:
        os.makedirs(_DIR, mode=0o700, exist_ok=True)
        tmp = f"{_path(key)}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(item, f)
        os.replace(tmp, _path(key))
    except OSError:
        return
    _puts += 1
    if _puts % 200 == 0:
        _purge()


def get(key: str) -> tuple[list, dict] | None:
    item = _local.get(key)
    if (not item or time.time() - item["t"] > TTL) and _SHARED:
        try:
            with open(_path(key), encoding="utf-8") as f:
                item = json.load(f)
            _local[key] = item
        except (OSError, ValueError):
            return None
    if not item or time.time() - item["t"] > TTL:
        return None
    return item["results"], item["extra"]


def _purge() -> None:
    cutoff = time.time() - TTL
    try:
        for name in os.listdir(_DIR):
            p = os.path.join(_DIR, name)
            try:
                if os.path.getmtime(p) < cutoff:
                    os.remove(p)
            except OSError:
                pass
    except OSError:
        pass
