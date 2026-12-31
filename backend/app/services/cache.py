"""Redis cache for expensive reads, invalidated by the tables a transaction writes."""

from __future__ import annotations

import functools
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi.encoders import jsonable_encoder

from app.metrics import cache_eviction_total, cache_hit_total, cache_miss_total
from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

CACHE_PREFIX = "dts:cache:"

TTLS = {
    "trust_scores": 60,
    "asset_lists": 30,
    "profiling": 300,
    "lineage": 600,
    "dashboard": 60,
    "classification": 300,
}

_ASSET_VIEWS = ("asset_lists", "trust_scores", "lineage", "dashboard", "classification")
TABLE_NAMESPACES: dict[str, tuple[str, ...]] = {
    "asset": _ASSET_VIEWS,
    "rule": ("trust_scores", "dashboard"),
    "validation_result": ("trust_scores", "dashboard"),
    "anomaly": ("trust_scores", "dashboard"),
    "metric_value": ("trust_scores", "dashboard"),
    "schema_snapshot": ("trust_scores", "profiling"),
    "job": ("profiling",),
    "lineage_edge": ("lineage",),
    "classification": ("classification",),
    "column": ("classification",),
    "sensitivity_label": ("classification",),
    "domain": ("dashboard", "trust_scores"),
    "domain_asset": ("dashboard", "trust_scores"),
    "data_contract": ("dashboard",),
    "sla_breach": ("dashboard",),
    "incident": ("dashboard",),
}


async def get_or_set(namespace: str, key: str, build: Callable[[], Awaitable[Any]]) -> Any:
    """Return the cached JSON value, or build, store and return it. Cache failures never surface."""
    cache_key = f"{CACHE_PREFIX}{namespace}:{key}"
    try:
        raw = await get_redis().get(cache_key)
        if raw is not None:
            cache_hit_total.labels(namespace).inc()
            return json.loads(raw)
    except Exception:
        logger.debug("Cache read failed for %s", cache_key)

    cache_miss_total.labels(namespace).inc()
    result = jsonable_encoder(await build())
    try:
        await get_redis().setex(cache_key, TTLS.get(namespace, 60), json.dumps(result))
    except Exception:
        logger.debug("Cache write failed for %s", cache_key)
    return result


def cached(ttl: int | None = None, key_builder: Callable[..., str] | None = None, namespace: str = "dashboard") -> Any:
    """Decorator form: ``@cached(ttl=60, key_builder=lambda asset_id: f"trust:{asset_id}")``."""

    def decorator(fn: Callable) -> Callable:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            suffix = (
                key_builder(*args, **kwargs)
                if key_builder
                else ":".join([*map(str, args), *(f"{k}={v}" for k, v in sorted(kwargs.items()))])
            )
            cache_key = f"{CACHE_PREFIX}{namespace}:{suffix}"
            try:
                raw = await get_redis().get(cache_key)
                if raw is not None:
                    cache_hit_total.labels(namespace).inc()
                    return json.loads(raw)
            except Exception:
                logger.debug("Cache read failed for %s", cache_key)
            cache_miss_total.labels(namespace).inc()
            result = await fn(*args, **kwargs)
            try:
                await get_redis().setex(cache_key, ttl or TTLS.get(namespace, 60), json.dumps(result, default=str))
            except Exception:
                logger.debug("Cache write failed for %s", cache_key)
            return result

        return wrapper

    return decorator


async def invalidate(namespace: str, pattern: str = "*") -> int:
    try:
        redis = get_redis()
        keys = [key async for key in redis.scan_iter(match=f"{CACHE_PREFIX}{namespace}:{pattern}", count=100)]
        if keys:
            await redis.delete(*keys)
            cache_eviction_total.labels(namespace).inc(len(keys))
        return len(keys)
    except Exception:
        logger.debug("Cache invalidation failed for %s", namespace)
        return 0


async def invalidate_tables(tables: set[str]) -> None:
    for namespace in {n for table in tables for n in TABLE_NAMESPACES.get(table, ())}:
        await invalidate(namespace)
