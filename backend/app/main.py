"""DataTrust Sentinel — FastAPI Application Entry Point."""

import asyncio
import logging
import signal
from contextlib import asynccontextmanager
from functools import partial
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import select

from app.api import api_router
from app.config import settings
from app.database import async_session_factory, engine
from app.errors import install_error_handlers
from app.logging_config import configure_logging
from app.metrics import MetricsMiddleware, metrics_endpoint
from app.middleware.audit import AuditLogMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security import SecurityHeadersMiddleware
from app.models.asset import Asset
from app.openapi_examples import install_examples
from app.scheduler.periodic import register_periodic_jobs
from app.scheduler.scheduler import configure_scheduler, shutdown_scheduler, start_scheduler
from app.services.cache import get_or_set
from app.services.event_bus import start_dispatcher, stop_dispatcher
from app.services.redis_client import close_redis, init_redis
from app.services.subscribers import register_subscribers

configure_logging()
logger = logging.getLogger(__name__)

WARM_ASSETS = 20


async def warm_cache() -> None:
    """Compute trust scores of the most critical assets before anyone asks."""
    from app.api.deps import get_default_org_id
    from app.api.domains import list_domains
    from app.api.trust_scores import build_trust_score

    try:
        async with async_session_factory() as db:
            assets = (
                (await db.execute(select(Asset).order_by(Asset.criticality.desc(), Asset.name).limit(WARM_ASSETS)))
                .scalars()
                .all()
            )
            for asset in assets:
                await get_or_set("trust_scores", str(asset.id), partial(build_trust_score, db, asset))
            # The dashboard's first page of domains, under the same key the endpoint reads.
            user = SimpleNamespace(org_id=get_default_org_id())
            await list_domains(pagination={"cursor": None, "limit": 50}, db=db, _auth=user)  # type: ignore[arg-type]  # only org_id is read
    except Exception:
        logger.warning("Cache warming skipped", exc_info=True)


def _watch_shutdown(app: FastAPI) -> None:
    """Report "shutting_down" as soon as a stop signal arrives, then let the server drain as usual."""
    for signum in (signal.SIGTERM, signal.SIGINT):
        previous = signal.getsignal(signum)
        if not callable(previous):
            continue

        def handler(number, frame, previous=previous):
            app.state.shutting_down = True
            previous(number, frame)

        try:
            signal.signal(signum, handler)
        except ValueError:  # not the main thread (tests)
            return


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()  # again: uvicorn may install its own handlers after import
    logger.info("Starting DataTrust Sentinel API")
    if settings.SECRET_KEY_IS_EPHEMERAL:
        logger.warning("DTS_SECRET_KEY is not set; using a random key, so sessions end when the process restarts")
    app.state.shutting_down = False
    try:
        app.state.redis = await init_redis()
    except Exception:
        logger.warning("Redis unavailable; rate limits and token revocation are kept in process memory")
        app.state.redis = None
    register_subscribers()
    await start_dispatcher()
    configure_scheduler()
    register_periodic_jobs()
    start_scheduler()
    _watch_shutdown(app)
    warming = asyncio.create_task(warm_cache()) if app.state.redis else None

    yield

    app.state.shutting_down = True
    if warming:
        warming.cancel()
        await asyncio.gather(warming, return_exceptions=True)
    shutdown_scheduler()
    await stop_dispatcher()
    await close_redis()
    await engine.dispose()
    logger.info("DataTrust Sentinel API shut down")
    logging.shutdown()


app = FastAPI(
    title="DataTrust Sentinel",
    description=(
        "AI-assisted data quality and observability: profiling, validation, anomaly and drift detection, "
        "PII classification, lineage and trust scores.\n\n"
        "Authenticate with `POST /api/v1/users/login` and send `Authorization: Bearer <access token>`."
    ),
    version="0.1.0",
    contact={"name": "DataTrust Sentinel team"},
    license_info={"name": "Proprietary"},
    lifespan=lifespan,
)
install_error_handlers(app)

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

install_examples(app)
