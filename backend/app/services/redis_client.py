"""Redis async client — singleton connection pool."""

from __future__ import annotations

import logging

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

_pool: aioredis.Redis | None = None


async def init_redis() -> aioredis.Redis:
    global _pool
    _pool = aioredis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
        max_connections=20,
    )
    await _pool.ping()
    logger.info("Redis connected: %s", settings.REDIS_URL)
    return _pool


async def close_redis() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None
        logger.info("Redis connection closed")


def get_redis() -> aioredis.Redis:
    if _pool is None:
        raise RuntimeError("Redis not initialised — call init_redis() first")
    return _pool
