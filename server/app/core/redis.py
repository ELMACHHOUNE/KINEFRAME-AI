from __future__ import annotations

import asyncio
import json
import time
from collections import defaultdict, deque
from typing import Any

from redis import asyncio as aioredis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_redis: aioredis.Redis | None = None
_available = False
_memory_cache: dict[str, tuple[float, Any]] = {}
_rate_windows: dict[str, deque[float]] = defaultdict(deque)


async def init_redis() -> bool:
    global _redis, _available
    if _redis is not None:
        return _available
    try:
        _redis = aioredis.from_url(
            settings.redis_url, encoding="utf-8", decode_responses=True, socket_timeout=2
        )
        await _redis.ping()
        _available = True
    except Exception:  # noqa: BLE001
        logger.warning("redis_unavailable", extra={"event": "redis_unavailable"})
        _redis = None
        _available = False
    return _available


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
    _redis = None


def redis_available() -> bool:
    return _available


def get_redis() -> aioredis.Redis | None:
    return _redis


async def cache_get_json(key: str) -> Any | None:
    if _redis is not None:
        try:
            value = await _redis.get(f"kf:cache:{key}")
            if value:
                return json.loads(value)
        except Exception:  # noqa: BLE001
            pass
    entry = _memory_cache.get(key)
    if entry and entry[0] > time.time():
        return entry[1]
    _memory_cache.pop(key, None)
    return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 3600) -> None:
    if _redis is not None:
        try:
            await _redis.setex(f"kf:cache:{key}", ttl_seconds, json.dumps(value, default=str))
            return
        except Exception:  # noqa: BLE001
            pass
    _memory_cache[key] = (time.time() + ttl_seconds, value)
    if len(_memory_cache) > 2000:
        now = time.time()
        for item in [k for k, (exp, _) in _memory_cache.items() if exp < now][:500]:
            _memory_cache.pop(item, None)


async def rate_limit(bucket: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
    now = time.time()
    if _redis is not None:
        try:
            key = f"kf:rate:{bucket}:{int(now // window_seconds)}"
            pipe = _redis.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds + 1)
            count, _ = await pipe.execute()
            return int(count) <= limit, max(0, limit - int(count))
        except Exception:  # noqa: BLE001
            pass
    window = _rate_windows[bucket]
    while window and window[0] < now - window_seconds:
        window.popleft()
    window.append(now)
    return len(window) <= limit, max(0, limit - len(window))


def reset_memory_state() -> None:
    _memory_cache.clear()
    _rate_windows.clear()
