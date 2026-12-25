from __future__ import annotations

import os
from datetime import date
from typing import Any

import app.models  # noqa: F401
import httpx
from app.core.config import Settings
from app.core.constants import LOCATIONS
from app.core.db import Base
from app.models import Location
from app.pipelines.runner import PipelineResult, run_pipeline
from sqlalchemy import create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

DEMO_DATE = date(2026, 3, 29)
TEST_DATABASE_URL_ENV = "TEST_DATABASE_URL"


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
        "required_sources": "toast,opentable,google_ads",
        "pipeline_lock_ttl_seconds": 600,
    }
    values.update(overrides)
    return Settings(**values)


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
