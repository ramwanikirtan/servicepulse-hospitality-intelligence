from __future__ import annotations

from typing import Any

from app.connectors.reservations import ReservationConnector
from app.connectors.types import NormalizedReservation
from app.schemas.provider import ResyReservationPayload

# Resy's booking states translated to the internal ones used by every metric.
STATUS_MAP = {
    "booked": "confirmed",
    "finished": "seated",
    "no_show": "no_show",
    "cancelled": "cancelled",
}


class ResyConnector(ReservationConnector):
    provider = "resy"
    path = "/providers/resy/reservations"

    def normalize(self, raw: dict[str, Any]) -> NormalizedReservation:
        payload = self._parse(ResyReservationPayload, raw, 0)
        return NormalizedReservation(
            provider=self.provider,
            external_id=payload.id,
            location_slug=payload.venue,
            business_date=payload.business_date,
            service=payload.shift,
            reserved_at=self._reserved_at(
                payload.id,
                payload.venue,
                payload.business_date,
                payload.starts_at,
                "starts_at",
            ),
            party_size=payload.num_seats,
            status=STATUS_MAP[payload.status],
            source=payload.channel,
        )
