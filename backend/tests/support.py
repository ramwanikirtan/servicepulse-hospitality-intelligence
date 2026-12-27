from __future__ import annotations

import os
from datetime import date
from typing import Any

import app.models  # noqa: F401
import httpx
from app.api.deps import (
    get_db,
    get_pipeline_client_dep,
    get_session_factory_dep,
)
from app.core.config import Settings, get_settings
from app.core.constants import LOCATIONS
from app.core.db import Base
from app.main import create_app
from app.models import Location
from app.pipelines.runner import PipelineResult, run_pipeline
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

DEMO_DATE = date(2026, 3, 29)
TEST_DATABASE_URL_ENV = "TEST_DATABASE_URL"
PROVIDERS = ["toast", "opentable", "google_ads", "resy", "meta_ads", "quickbooks"]
REQUIRED_SOURCES = ["toast", "opentable", "google_ads", "resy", "meta_ads"]
RESY_STATUSES = {
    "booked": "confirmed",
    "finished": "seated",
    "no_show": "no_show",
    "cancelled": "cancelled",
}


def provider_statuses(**overrides: str) -> dict[str, str]:
    """Every provider succeeded, apart from the given overrides."""
    return {provider: "success" for provider in PROVIDERS} | overrides


def source_reservations(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """Raw bookings from both providers, using OpenTable's field names."""
    return dataset["opentable"]["reservations"] + [
        {
            "id": row["id"],
            "location": row["venue"],
            "business_date": row["business_date"],
            "reservation_time": row["starts_at"],
            "service": row["shift"],
            "party_size": row["num_seats"],
            "status": RESY_STATUSES[row["status"]],
            "source": row["channel"],
        }
        for row in dataset["resy"]["reservations"]
    ]


def source_campaigns(dataset: dict[str, Any]) -> list[dict[str, Any]]:
    """Raw campaign rows from both ad platforms, using Google Ads' field names."""
    return dataset["google_ads"]["campaigns"] + [
        {
            "campaign_id": row["campaign_id"],
            "campaign_name": row["campaign_name"],
            "location": row["location"],
            "business_date": row["business_date"],
            "impressions": row["impressions"],
            "clicks": row["link_clicks"],
            "spend": row["amount_spent"],
            "attributed_revenue": row["purchase_value"],
            "currency": row["currency"],
        }
        for row in dataset["meta_ads"]["campaigns"]
    ]


def make_test_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "demo_date": DEMO_DATE,
        "mock_base_url": "http://mock-providers",
        "database_url": "sqlite+pysqlite:///:memory:",
        "connector_backoff_seconds": 0.0,
        "connector_max_backoff_seconds": 0.0,
        "connector_max_attempts": 3,
        "connector_page_size": 2,
        "connector_max_pages": 200,
        "required_sources": "toast,opentable,google_ads,resy,meta_ads",
        "pipeline_lock_ttl_seconds": 600,
    }
    values.update(overrides)
    return Settings(**values)


def make_api_client(
    engine: Engine,
    *,
    settings: Settings | None = None,
    pipeline_client: httpx.Client | None = None,
    session_factory: sessionmaker[Session] | None = None,
) -> TestClient:
    application = create_app()

    def override_get_db():
        session = Session(engine, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_db] = override_get_db
    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings
    if pipeline_client is not None:
        application.dependency_overrides[get_pipeline_client_dep] = lambda: pipeline_client
    if session_factory is not None:
        application.dependency_overrides[get_session_factory_dep] = lambda: session_factory
    return TestClient(application)


def add_locations(engine: Engine) -> None:
    with Session(engine) as session:
        if session.scalar(select(Location.id).limit(1)) is not None:
            return
        for item in LOCATIONS:
            session.add(
                Location(
                    slug=str(item["slug"]),
                    name=str(item["name"]),
                    capacity=int(item["capacity"]),
                    timezone=str(item["timezone"]),
                )
            )
        session.commit()


def make_test_engine() -> Engine:
    """Create an empty schema for one test (PostgreSQL when TEST_DATABASE_URL is set)."""
    external_url = os.environ.get(TEST_DATABASE_URL_ENV, "").strip()
    if external_url:
        engine = create_engine(external_url, pool_pre_ping=True)
        Base.metadata.drop_all(engine)
    else:
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    Base.metadata.create_all(engine)
    add_locations(engine)
    return engine


def dispose_test_engine(engine: Engine) -> None:
    Base.metadata.drop_all(engine)
    engine.dispose()


def run_pipeline_for(
    engine: Engine,
    client: httpx.Client,
    settings: Settings,
    business_date: date,
    *,
    demo_date: date = DEMO_DATE,
    trigger: str = "test",
    providers: list[str] | None = None,
) -> PipelineResult:
    with Session(engine, expire_on_commit=False) as session:
        return run_pipeline(
            session,
            business_date,
            trigger=trigger,
            settings=settings,
            client=client,
            demo_date=demo_date,
            providers=providers,
        )
