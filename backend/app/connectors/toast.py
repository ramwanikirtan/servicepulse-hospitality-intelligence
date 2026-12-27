from __future__ import annotations

from datetime import date
from typing import Any

from app.connectors.base import BaseConnector, as_money
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedOrder, NormalizedRefund
from app.core.time import business_date_for
from app.schemas.provider import ToastOrderPayload


class ToastConnector(BaseConnector):
    provider = "toast"
    dataset = "orders"
    path = "/providers/toast/orders"

    def fetch(self, business_date: date, *, include_future: bool = False) -> FetchResult:
        raw_items, pages, attempts = self._fetch_pages(
            self.path, {"business_date": business_date.isoformat()}
        )
        records: list[NormalizedOrder] = []
        seen: set[str] = set()
        for raw in raw_items:
            record = self.normalize(raw)
            assert isinstance(record, NormalizedOrder)
            if record.external_id in seen:
                raise PayloadValidationError(
                    f"{self.provider}: duplicate order id '{record.external_id}'"
                )
            if record.business_date != business_date:
                raise PayloadValidationError(
                    f"{self.provider}: order '{record.external_id}' business_date "
                    f"{record.business_date} does not match requested {business_date}"
                )
            seen.add(record.external_id)
            records.append(record)
        return FetchResult(records=records, pages_fetched=pages, attempts=attempts)

    def normalize(self, raw: dict[str, Any]) -> NormalizedOrder:
        payload = self._parse(ToastOrderPayload, raw, 0)
        timezone = self._location_timezone(payload.location)
        self._require_currency(payload.currency)
        placed_at = self._aware_utc(payload.placed_at, "placed_at")
        derived_date = business_date_for(placed_at, timezone)
        if derived_date != payload.business_date:
            raise PayloadValidationError(
                f"{self.provider}: order '{payload.id}' business_date {payload.business_date} "
                f"does not match Europe/London date {derived_date}"
            )

        refunds: list[NormalizedRefund] = []
        seen_refunds: set[str] = set()
        for refund in payload.refunds:
            if refund.refund_id in seen_refunds:
                raise PayloadValidationError(
                    f"{self.provider}: duplicate refund id '{refund.refund_id}'"
                )
            seen_refunds.add(refund.refund_id)
            refunded_at = self._aware_utc(refund.created_at, "refund.created_at")
            if refunded_at < placed_at:
                raise PayloadValidationError(
                    f"{self.provider}: refund '{refund.refund_id}' is dated before its order"
                )
            refunds.append(
                NormalizedRefund(
                    external_id=refund.refund_id,
                    amount=as_money(refund.amount),
                    refunded_at=refunded_at,
                )
            )

        return NormalizedOrder(
            provider=self.provider,
            external_id=payload.id,
            location_slug=payload.location,
            business_date=payload.business_date,
            placed_at=placed_at,
            service=payload.service,
            covers=payload.covers,
            gross_sales=as_money(payload.gross_sales),
            food_sales=as_money(payload.food_sales),
            beverage_sales=as_money(payload.beverage_sales),
            discounts=as_money(payload.discounts),
            tax=as_money(payload.tax),
            tips=as_money(payload.tips),
            status=payload.status,
            currency=payload.currency,
            refunds=tuple(refunds),
        )
