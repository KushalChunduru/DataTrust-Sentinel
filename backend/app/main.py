"""DataTrust Sentinel — FastAPI Application Entry Point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.api import api_router
from app.config import settings
from app.database import engine
from app.logging_config import configure_logging
from app.metrics import MetricsMiddleware, metrics_endpoint
from app.middleware.audit import AuditLogMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security import SecurityHeadersMiddleware
from app.scheduler.scheduler import configure_scheduler, shutdown_scheduler, start_scheduler
from app.services.event_bus import start_dispatcher, stop_dispatcher
from app.services.redis_client import close_redis, init_redis

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()  # again: uvicorn may install its own handlers after import
    logger.info("Starting DataTrust Sentinel API")
    if settings.SECRET_KEY_IS_EPHEMERAL:
        logger.warning("DTS_SECRET_KEY is not set; using a random key, so sessions end when the process restarts")
    try:
        app.state.redis = await init_redis()
    except Exception:
        logger.warning("Redis unavailable; rate limits and token revocation are kept in process memory")
        app.state.redis = None
    await start_dispatcher()
    configure_scheduler()
    start_scheduler()

    yield

    shutdown_scheduler()
    await stop_dispatcher()
    await close_redis()
    await engine.dispose()
    logger.info("DataTrust Sentinel API shut down")


app = FastAPI(
    title="DataTrust Sentinel",
    description="AI-Assisted Data Quality & Observability Platform",
    version="0.1.0",
    lifespan=lifespan,
)

# The middleware added last runs first.
app.add_middleware(RateLimitMiddleware)
app.add_middleware(AuditLogMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Retry-After"],
)
Instrumentator().instrument(app)
app.add_middleware(MetricsMiddleware)
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(api_router)
app.add_route("/metrics", metrics_endpoint, methods=["GET"], include_in_schema=False)
