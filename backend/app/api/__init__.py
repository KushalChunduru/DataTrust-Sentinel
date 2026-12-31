from fastapi import APIRouter

from app.api import (
    alerts,
    anomalies,
    assets,
    audit,
    classification,
    contracts,
    domains,
    health,
    incidents,
    jobs,
    lineage,
    monitors,
    profiling,
    reports,
    rules,
    scheduler,
    sources,
    trust_scores,
    upload,
    users,
    webhooks,
    ws,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(sources.router, prefix="/sources", tags=["Sources"])
api_router.include_router(assets.router, prefix="/assets", tags=["Assets"])
api_router.include_router(profiling.router, prefix="/profiling", tags=["Profiling"])
api_router.include_router(rules.router, prefix="/rules", tags=["Rules"])
api_router.include_router(anomalies.router, prefix="/anomalies", tags=["Anomalies"])
api_router.include_router(incidents.router, prefix="/incidents", tags=["Incidents"])
api_router.include_router(trust_scores.router, prefix="/trust-scores", tags=["Trust Scores"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
api_router.include_router(alerts.router, prefix="/alerts", tags=["Alerts"])
api_router.include_router(monitors.router, prefix="/monitors", tags=["Monitors"])
api_router.include_router(scheduler.router, prefix="/scheduler", tags=["Scheduler"])
api_router.include_router(upload.router, prefix="/upload", tags=["Upload"])
api_router.include_router(contracts.router, prefix="/contracts", tags=["Contracts"])
api_router.include_router(users.router, prefix="/users", tags=["Auth"])
api_router.include_router(classification.router, prefix="/classification", tags=["Classification"])
api_router.include_router(lineage.router, prefix="/lineage", tags=["Lineage"])
api_router.include_router(audit.router, prefix="/audit", tags=["Audit"])
api_router.include_router(domains.router, prefix="/domains", tags=["Domains"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["Webhooks"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["Jobs"])
api_router.include_router(anomalies.ml_router, prefix="/ml", tags=["Anomalies"])
api_router.include_router(ws.router, tags=["WebSocket"])
