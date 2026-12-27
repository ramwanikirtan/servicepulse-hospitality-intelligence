from __future__ import annotations

from typing import Any

from app.connectors.reservations import ReservationConnector
from app.connectors.types import NormalizedReservation
from app.schemas.provider import ReservationPayload


class OpenTableConnector(ReservationConnector):
    provider = "opentable"
    path = "/providers/opentable/reservations"

    def normalize(self, raw: dict[str, Any]) -> NormalizedReservation:
        payload = self._parse(ReservationPayload, raw, 0)
        return NormalizedReservation(
            provider=self.provider,
            external_id=payload.id,
            location_slug=payload.location,
            business_date=payload.business_date,
            service=payload.service,
            reserved_at=self._reserved_at(
                payload.id,
                payload.location,
                payload.business_date,
                payload.reservation_time,
                "reservation_time",
            ),
            party_size=payload.party_size,
            status=payload.status,
            source=payload.source,
        )
