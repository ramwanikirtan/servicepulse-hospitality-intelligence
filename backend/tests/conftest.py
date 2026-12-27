from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from app.core.config import Settings, get_settings
from fastapi.testclient import TestClient
from mock_providers.app.main import app as mock_app
from mock_providers.app.main import store as mock_store
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from support import dispose_test_engine, make_test_engine, make_test_settings


def pytest_configure(config: pytest.Config) -> None:
    # Keep API tests deterministic regardless of the shell date.
    os.environ["DEMO_DATE"] = "2026-03-29"
    get_settings.cache_clear()


@pytest.fixture
def db_engine() -> Generator[Engine, None, None]:
    engine = make_test_engine()
    try:
        yield engine
    finally:
        dispose_test_engine(engine)


@pytest.fixture
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(bind=db_engine, expire_on_commit=False, autoflush=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_settings() -> Settings:
    return make_test_settings(connector_page_size=25)


@pytest.fixture
def mock_client() -> Generator[TestClient, None, None]:
    mock_store.load_dataset({})
    mock_store.clear_faults()
    client = TestClient(mock_app, base_url="http://mock-providers")
    try:
        yield client
    finally:
        client.close()
        mock_store.load_dataset({})
        mock_store.clear_faults()
