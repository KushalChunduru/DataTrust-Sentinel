"""Prometheus metrics for DataTrust Sentinel."""

import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

api_request_total = Counter("api_request_total", "Total API requests", ["method", "endpoint", "status_code"])
api_request_duration_seconds = Histogram(
    "api_request_duration_seconds",
    "API request duration in seconds",
    ["method", "endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
profiling_job_duration_seconds = Histogram(
    "profiling_job_duration_seconds", "Duration of profiling jobs", ["asset_type", "status"]
)
anomaly_detected_total = Counter("anomaly_detected_total", "Total anomalies detected", ["severity", "asset_type"])
trust_score_current = Gauge("trust_score_current", "Current trust score for an asset", ["asset_id", "domain"])
rule_execution_total = Counter("rule_execution_total", "Total rule executions", ["rule_type", "status"])
active_connections = Gauge("active_connections", "Open data source connections", ["connector_type"])
http_requests_in_progress = Gauge("http_requests_in_progress", "HTTP requests currently being served")
cache_hit_total = Counter("cache_hit_total", "Cache hits", ["namespace"])
cache_miss_total = Counter("cache_miss_total", "Cache misses", ["namespace"])
cache_eviction_total = Counter("cache_eviction_total", "Cache entries invalidated", ["namespace"])


class MetricsMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        status_code = 500

        async def capture_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        start = time.monotonic()
        http_requests_in_progress.inc()
        try:
            await self.app(scope, receive, capture_status)
        finally:
            http_requests_in_progress.dec()
            # Label by route template, never the raw path, to keep the number of series bounded.
            # Newer FastAPI keeps the prefixed template here; older versions put it on the route itself.
            context = scope.get("fastapi", {}).get("effective_route_context")
            endpoint = getattr(context, "path", None) or getattr(scope.get("route"), "path", "unmatched")
            api_request_total.labels(scope["method"], endpoint, status_code).inc()
            api_request_duration_seconds.labels(scope["method"], endpoint).observe(time.monotonic() - start)


async def metrics_endpoint(request: Request) -> Response:
    return Response(content=generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})
