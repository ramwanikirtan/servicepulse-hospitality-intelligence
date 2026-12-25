from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.connectors.base import BaseConnector
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedReservation
from app.core.constants import RESERVATION_FUTURE_DAYS
from app.core.time import business_date_for
from app.schemas.provider import ReservationPayload


class OpenTableConnector(BaseConnector):
    provider = "opentable"
    dataset = "reservations"
    path = "/providers/opentable/reservations"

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

    def normalize(self, raw: dict[str, Any]) -> NormalizedReservation:
        payload = self._parse(ReservationPayload, raw, 0)
        timezone = self._location_timezone(payload.location)
        reserved_at = self._aware_utc(payload.reservation_time, "reservation_time")
        derived_date = business_date_for(reserved_at, timezone)
        if derived_date != payload.business_date:
            raise PayloadValidationError(
                f"{self.provider}: reservation '{payload.id}' business_date "
                f"{payload.business_date} does not match Europe/London date {derived_date}"
            )
        return NormalizedReservation(
            provider=self.provider,
            external_id=payload.id,
            location_slug=payload.location,
            business_date=payload.business_date,
            service=payload.service,
            reserved_at=reserved_at,
            party_size=payload.party_size,
            status=payload.status,
            source=payload.source,
        )
