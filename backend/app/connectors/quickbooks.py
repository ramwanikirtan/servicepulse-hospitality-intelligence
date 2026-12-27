from __future__ import annotations

from datetime import date
from typing import Any

from app.connectors.base import BaseConnector, as_money
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedExpense
from app.schemas.provider import QuickBooksExpensePayload


class QuickBooksConnector(BaseConnector):
    provider = "quickbooks"
    dataset = "expenses"
    path = "/providers/quickbooks/expenses"

    def fetch(self, business_date: date, *, include_future: bool = False) -> FetchResult:
        raw_items, pages, attempts = self._fetch_pages(
            self.path, {"business_date": business_date.isoformat()}
        )
        records: list[NormalizedExpense] = []
        seen: set[str] = set()
        for raw in raw_items:
            record = self.normalize(raw)
            if record.external_id in seen:
                raise PayloadValidationError(
                    f"{self.provider}: duplicate expense id '{record.external_id}'"
                )
            if record.business_date != business_date:
                raise PayloadValidationError(
                    f"{self.provider}: expense '{record.external_id}' business_date "
                    f"{record.business_date} does not match requested {business_date}"
                )
            seen.add(record.external_id)
            records.append(record)
        return FetchResult(records=records, pages_fetched=pages, attempts=attempts)

    def normalize(self, raw: dict[str, Any]) -> NormalizedExpense:
        payload = self._parse(QuickBooksExpensePayload, raw, 0)
        self._location_timezone(payload.location)
        self._require_currency(payload.currency)
        return NormalizedExpense(
            provider=self.provider,
            external_id=payload.id,
            location_slug=payload.location,
            business_date=payload.business_date,
            category=payload.category,
            vendor=payload.vendor,
            amount=as_money(payload.amount),
            currency=payload.currency,
        )
