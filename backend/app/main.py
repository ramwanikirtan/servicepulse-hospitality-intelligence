from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    alerts,
    analytics,
    health,
    integrations,
    jobs,
    locations,
    overview,
    reports,
    sync_runs,
)
from app.core.config import get_settings
from app.core.logging import configure_logging


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = FastAPI(
        title="ServicePulse API",
        version="0.1.0",
        description=(
            "Hospitality operations API. Data flows from mock HTTP providers through "
            "Python connectors and validation into PostgreSQL, then out through this API."
        ),
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    application.include_router(health.router)
    application.include_router(alerts.router, prefix="/api/v1")
    application.include_router(analytics.router, prefix="/api/v1")
    application.include_router(integrations.router, prefix="/api/v1")
    application.include_router(jobs.router, prefix="/api/v1")
    application.include_router(locations.router, prefix="/api/v1")
    application.include_router(overview.router, prefix="/api/v1")
    application.include_router(reports.router, prefix="/api/v1")
    application.include_router(sync_runs.router, prefix="/api/v1")
    return application


app = create_app()
