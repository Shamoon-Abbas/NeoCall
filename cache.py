# cache.py
# Simple disk-backed JSON cache for question -> answer mappings

import json
import os
from threading import Lock

CACHE_PATH = "cache.json"
_lock = Lock()
_cache = None

def _load_cache():
    global _cache
    if _cache is not None:
        return _cache
    if not os.path.exists(CACHE_PATH):
        _cache = {}
        return _cache
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            _cache = json.load(f)
    except Exception:
        _cache = {}
    return _cache

def _save_cache():
    global _cache
    if _cache is None:
        return
    try:
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_cache, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CACHE_PATH)
    except Exception:
        pass

def get_cached(key: str):
    k = (key or "").strip().lower()
    if not k:
        return None
    with _lock:
        c = _load_cache()
        return c.get(k)

def set_cached(key: str, value: str):
    if not key:
        return
    with _lock:
        c = _load_cache()
        c[(key or "").strip().lower()] = value
        _save_cache()

def clear_cache():
    global _cache
    with _lock:
        _cache = {}
        try:
            if os.path.exists(CACHE_PATH):
                os.remove(CACHE_PATH)
        except Exception:
            pass
