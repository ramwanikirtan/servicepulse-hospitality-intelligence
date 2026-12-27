from __future__ import annotations

from datetime import date, datetime, timedelta

from app.connectors.base import BaseConnector
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedReservation
from app.core.constants import RESERVATION_FUTURE_DAYS
from app.core.time import business_date_for


class ReservationConnector(BaseConnector):
    """Shared fetch for booking providers; subclasses map their own fields."""

    dataset = "reservations"
    path: str

    def fetch(self, business_date: date, *, include_future: bool = False) -> FetchResult:
        date_to = (
            business_date + timedelta(days=RESERVATION_FUTURE_DAYS)
            if include_future
            else business_date
        )
        raw_items, pages, attempts = self._fetch_pages(
            self.path,
            {
                "date_from": business_date.isoformat(),
                "date_to": date_to.isoformat(),
            },
        )
        records: list[NormalizedReservation] = []
        seen: set[str] = set()
        for raw in raw_items:
            record = self.normalize(raw)
            assert isinstance(record, NormalizedReservation)
            if record.external_id in seen:
                raise PayloadValidationError(
                    f"{self.provider}: duplicate reservation id '{record.external_id}'"
                )
            if not (business_date <= record.business_date <= date_to):
                raise PayloadValidationError(
                    f"{self.provider}: reservation '{record.external_id}' outside "
                    f"requested range {business_date}..{date_to}"
                )
            seen.add(record.external_id)
            records.append(record)
        return FetchResult(records=records, pages_fetched=pages, attempts=attempts)

    def _reserved_at(
        self, external_id: str, location: str, business_date: date, value: datetime, field: str
    ) -> datetime:
        """Return the UTC time after checking it falls on the stated London date."""
        timezone = self._location_timezone(location)
        reserved_at = self._aware_utc(value, field)
        derived_date = business_date_for(reserved_at, timezone)
        if derived_date != business_date:
            raise PayloadValidationError(
                f"{self.provider}: reservation '{external_id}' business_date "
                f"{business_date} does not match Europe/London date {derived_date}"
            )
        return reserved_at
