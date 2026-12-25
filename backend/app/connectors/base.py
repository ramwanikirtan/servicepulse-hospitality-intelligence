from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.connectors.errors import ConnectorError, PayloadValidationError
from app.connectors.types import FetchResult
from app.core.config import Settings, get_settings
from app.core.constants import LOCATION_TIMEZONES, SUPPORTED_CURRENCY
from app.core.time import ensure_utc

T = TypeVar("T", bound=BaseModel)
TWO_PLACES = Decimal("0.01")


def as_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int
    backoff_seconds: float
    max_backoff_seconds: float


class BaseConnector(ABC):
    """Shared provider contract: fetch pages with retries, normalize and validate."""

    provider: str
    dataset: str

    def __init__(
        self,
        client: httpx.Client,
        base_url: str,
        settings: Settings | None = None,
    ) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.settings = settings or get_settings()

    @abstractmethod
    def fetch(self, business_date: date, *, include_future: bool = False) -> FetchResult:
        """Fetch all pages for a business date and return normalized records."""

    @abstractmethod
    def normalize(self, raw: dict[str, Any]) -> object:
        """Validate one provider record and return the internal representation."""

    @property
    def retry_policy(self) -> RetryPolicy:
        return RetryPolicy(
            max_attempts=max(1, self.settings.connector_max_attempts),
            backoff_seconds=self.settings.connector_backoff_seconds,
            max_backoff_seconds=self.settings.connector_max_backoff_seconds,
        )

    def _request_page(self, path: str, params: dict[str, Any]) -> tuple[dict[str, Any], int]:
        policy = self.retry_policy
        attempts = 0
        last_error = "unknown error"
        while attempts < policy.max_attempts:
            attempts += 1
            try:
                response = self.client.get(
                    self.base_url + path,
                    params=params,
                    timeout=self.settings.http_timeout_seconds,
                )
            except httpx.HTTPError as exc:
                last_error = f"network error: {exc}"
                if attempts < policy.max_attempts:
                    self._sleep(attempts)
                continue

            status = response.status_code
            if status == 429 or status >= 500:
                last_error = f"HTTP {status}"
                if attempts < policy.max_attempts:
                    self._sleep(attempts, retry_after=_retry_after(response))
                continue
            if status >= 400:
                raise ConnectorError(
                    f"{self.provider}: HTTP {status}: {response.text[:200]}",
                    attempts=attempts,
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise ConnectorError(
                    f"{self.provider}: invalid JSON response", attempts=attempts
                ) from exc
            if not isinstance(payload, dict):
                raise ConnectorError(
                    f"{self.provider}: response must be a JSON object", attempts=attempts
                )
            return payload, attempts

        raise ConnectorError(
            f"{self.provider}: {last_error} after {attempts} attempts", attempts=attempts
        )

    def _sleep(self, attempt: int, retry_after: float | None = None) -> None:
        policy = self.retry_policy
        delay = policy.backoff_seconds * (2 ** (attempt - 1))
        if retry_after is not None:
            delay = max(delay, retry_after)
        delay = min(delay, policy.max_backoff_seconds)
        if delay > 0:
            time.sleep(delay)

    def _fetch_pages(
        self, path: str, params: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], int, int]:
        items: list[dict[str, Any]] = []
        cursor: str | None = None
        pages = 0
        total_attempts = 0
        while True:
            page_params = dict(params)
            page_params["limit"] = self.settings.connector_page_size
            if cursor is not None:
                page_params["cursor"] = cursor
            payload, attempts = self._request_page(path, page_params)
            total_attempts += attempts
            pages += 1
            page_items = payload.get("items")
            if not isinstance(page_items, list):
                raise ConnectorError(
                    f"{self.provider}: response is missing an items list",
                    attempts=total_attempts,
                )
            for item in page_items:
                if not isinstance(item, dict):
                    raise ConnectorError(
                        f"{self.provider}: page items must be objects",
                        attempts=total_attempts,
                    )
                items.append(item)
            next_cursor = payload.get("next_cursor")
            if next_cursor in (None, ""):
                break
            if not isinstance(next_cursor, str):
                raise ConnectorError(
                    f"{self.provider}: next_cursor must be a string",
                    attempts=total_attempts,
                )
            cursor = next_cursor
            if pages >= self.settings.connector_max_pages:
                raise ConnectorError(
                    f"{self.provider}: pagination exceeded "
                    f"{self.settings.connector_max_pages} pages",
                    attempts=total_attempts,
                )
        return items, pages, total_attempts

    def _parse(self, model: type[T], raw: dict[str, Any], index: int) -> T:
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            raise PayloadValidationError(
                f"{self.provider}: record {index} invalid at {location}: "
                f"{first.get('msg', 'validation error')}"
            ) from exc

    def _location_timezone(self, slug: str) -> str:
        if slug not in LOCATION_TIMEZONES:
            raise PayloadValidationError(f"{self.provider}: unknown location '{slug}'")
        return LOCATION_TIMEZONES[slug]

    def _require_currency(self, currency: str) -> None:
        if currency != SUPPORTED_CURRENCY:
            raise PayloadValidationError(f"{self.provider}: unsupported currency '{currency}'")

    def _aware_utc(self, value: datetime, field: str) -> datetime:
        if value.tzinfo is None:
            raise PayloadValidationError(f"{self.provider}: {field} must include a timezone")
        return ensure_utc(value)


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    return max(0.0, min(seconds, 60.0))
