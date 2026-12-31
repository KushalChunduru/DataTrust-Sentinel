"""Redis cache layer with decorator and invalidation."""

from __future__ import annotations

import functools
import json
import logging
from typing import Any, Callable

from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

CACHE_PREFIX = "dts:cache:"

TTLS = {
    "trust_scores": 60,
    "asset_lists": 30,
    "profiling": 300,
    "lineage": 600,
    "dashboard": 60,
}

_hits = 0
_misses = 0


def cache_metrics() -> dict[str, int]:
    return {"hits": _hits, "misses": _misses}


def cached(namespace: str, ttl: int | None = None, key_builder: Callable[..., str] | None = None):
    """Decorator that caches async function results in Redis.

    Args:
        namespace: Cache key namespace (used to look up TTL from TTLS if ttl not given).
        ttl: Override TTL in seconds.
        key_builder: Optional callable(args, kwargs) -> str for custom cache keys.
    """
    _ttl = ttl or TTLS.get(namespace, 60)

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            global _hits, _misses
            if key_builder:
                suffix = key_builder(*args, **kwargs)
            else:
                parts = [str(a) for a in args] + [f"{k}={v}" for k, v in sorted(kwargs.items())]
                suffix = ":".join(parts)
            cache_key = f"{CACHE_PREFIX}{namespace}:{suffix}"

            try:
                r = get_redis()
                raw = await r.get(cache_key)
                if raw is not None:
                    _hits += 1
                    return json.loads(raw)
            except Exception:
                pass

            _misses += 1
            result = await fn(*args, **kwargs)

            try:
                r = get_redis()
                await r.setex(cache_key, _ttl, json.dumps(result, default=str))
            except Exception:
                logger.debug("Cache write failed for %s", cache_key)

            return result

        wrapper.invalidate = lambda pattern="*": _invalidate(namespace, pattern)
        return wrapper

    return decorator


async def _invalidate(namespace: str, pattern: str = "*") -> int:
    try:
        r = get_redis()
        full_pattern = f"{CACHE_PREFIX}{namespace}:{pattern}"
        keys = []
        async for key in r.scan_iter(match=full_pattern, count=100):
            keys.append(key)
        if keys:
            await r.delete(*keys)
            logger.info("Invalidated %d cache keys matching %s", len(keys), full_pattern)
        return len(keys)
    except Exception:
        logger.debug("Cache invalidation failed for %s", namespace)
        return 0


async def invalidate_namespace(namespace: str) -> int:
    return await _invalidate(namespace)
