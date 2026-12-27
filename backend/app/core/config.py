from __future__ import annotations

from datetime import date
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    demo_date: date | None = None
    timezone: str = "Europe/London"

    # repr=False keeps the database password out of logs and error messages.
    database_url: str = Field(
        default="postgresql+psycopg://servicepulse:servicepulse@localhost:5432/servicepulse",
        repr=False,
    )
    mock_base_url: str = "http://localhost:8100"

    http_timeout_seconds: float = 10.0
    connector_max_attempts: int = 3
    connector_backoff_seconds: float = 0.25
    connector_max_backoff_seconds: float = 4.0
    connector_page_size: int = 25
    connector_max_pages: int = 200

    backfill_days: int = 90
    required_sources: str = "toast,opentable,google_ads,resy,meta_ads"
    pipeline_lock_ttl_seconds: int = 600

    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    @property
    def required_source_list(self) -> list[str]:
        return [item.strip() for item in self.required_sources.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
