from fastapi import APIRouter

from app.api import alerts, anomalies, assets, health, incidents, monitors, profiling, reports, rules, scheduler, sources, trust_scores, upload, users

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
api_router.include_router(users.router, prefix="/users", tags=["Users"])
