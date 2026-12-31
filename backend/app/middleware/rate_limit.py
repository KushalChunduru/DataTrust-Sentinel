"""Sliding window rate limiting, backed by Redis with an in-process fallback."""

import logging
import math
import time
import uuid
from collections import defaultdict, deque

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.auth import decode_token
from app.config import settings

logger = logging.getLogger(__name__)

WINDOW = 60
LOGIN_PATH = "/api/v1/users/login"
UPLOAD_PATH = "/api/v1/upload/csv"
EXPENSIVE_PATHS = {"/api/v1/profiling/runs", "/api/v1/classification/scan", "/api/v1/reports/generate"}
EXEMPT_PATHS = {"/api/v1/health", "/api/v1/health/ready", "/metrics"}


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app
        self._local: defaultdict[str, deque[float]] = defaultdict(deque)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "").rstrip("/")
        if scope["type"] != "http" or scope["method"] == "OPTIONS" or path in EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        key, limit = self._bucket(scope, path)
        redis = getattr(scope["app"].state, "redis", None)
        count = await self._hit(redis, key)
        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(max(0, limit - count)),
            "X-RateLimit-Reset": str(math.ceil(time.time() + WINDOW)),
        }

        if count > limit:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded", "retry_after": WINDOW},
                headers={**headers, "Retry-After": str(WINDOW)},
            )
            await response(scope, receive, send)
            return

        async def send_with_limits(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(headers)
            await send(message)

        await self.app(scope, receive, send_with_limits)

    def _bucket(self, scope: Scope, path: str) -> tuple[str, int]:
        client = scope.get("client")
        ip = client[0] if client else "unknown"
        method = scope["method"]

        if method == "POST" and path == LOGIN_PATH:
            return f"rl:login:{ip}", settings.RATE_LIMIT_LOGIN

        scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
        payload = decode_token(token, "access") if scheme.lower() == "bearer" else None
        identity = payload["sub"] if payload else ip

        if method == "POST" and path == UPLOAD_PATH:
            return f"rl:upload:{identity}", settings.RATE_LIMIT_UPLOAD
        if method == "POST" and path in EXPENSIVE_PATHS:
            return f"rl:expensive:{identity}", settings.RATE_LIMIT_EXPENSIVE
        limit = settings.RATE_LIMIT_DEFAULT if payload else settings.RATE_LIMIT_ANONYMOUS
        return f"rl:{identity}", limit

    async def _hit(self, redis, key: str) -> int:
        now = time.time()
        if redis:
            try:
                pipe = redis.pipeline()
                pipe.zremrangebyscore(key, 0, now - WINDOW)
                pipe.zadd(key, {str(uuid.uuid4()): now})
                pipe.zcard(key)
                pipe.expire(key, WINDOW + 1)
                return int((await pipe.execute())[2])
            except Exception:
                logger.warning("Redis unavailable; rate limiting in process memory")
        hits = self._local[key]
        while hits and hits[0] <= now - WINDOW:
            hits.popleft()
        hits.append(now)
        return len(hits)
