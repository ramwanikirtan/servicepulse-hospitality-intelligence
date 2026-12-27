from __future__ import annotations

from collections.abc import Generator

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import get_session_factory


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def get_session_factory_dep() -> sessionmaker[Session]:
    return get_session_factory()


def get_pipeline_client_dep() -> httpx.Client | None:
    return None
