from __future__ import annotations

from datetime import date

from app.connectors.base import BaseConnector
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedAdPerformance


class AdsConnector(BaseConnector):
    """Shared daily fetch for ad platforms; subclasses map their own fields."""

    dataset = "ads"
    path: str

    def fetch(self, business_date: date, *, include_future: bool = False) -> FetchResult:
        raw_items, pages, attempts = self._fetch_pages(
            self.path, {"business_date": business_date.isoformat()}
        )
        records: list[NormalizedAdPerformance] = []
        seen: set[str] = set()
        for raw in raw_items:
            record = self.normalize(raw)
            assert isinstance(record, NormalizedAdPerformance)
            if record.campaign_id in seen:
                raise PayloadValidationError(
                    f"{self.provider}: duplicate campaign id '{record.campaign_id}'"
                )
            if record.business_date != business_date:
                raise PayloadValidationError(
                    f"{self.provider}: campaign '{record.campaign_id}' business_date "
                    f"{record.business_date} does not match requested {business_date}"
                )
            seen.add(record.campaign_id)
            records.append(record)
        return FetchResult(records=records, pages_fetched=pages, attempts=attempts)
