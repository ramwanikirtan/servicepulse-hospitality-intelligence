from __future__ import annotations

from datetime import date
from typing import Any

from app.connectors.base import BaseConnector, as_money
from app.connectors.errors import PayloadValidationError
from app.connectors.types import FetchResult, NormalizedAdPerformance
from app.schemas.provider import GoogleAdCampaignPayload


class GoogleAdsConnector(BaseConnector):
    provider = "google_ads"
    dataset = "ads"
    path = "/providers/google_ads/campaigns"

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

    def normalize(self, raw: dict[str, Any]) -> NormalizedAdPerformance:
        payload = self._parse(GoogleAdCampaignPayload, raw, 0)
        self._location_timezone(payload.location)
        self._require_currency(payload.currency)
        return NormalizedAdPerformance(
            provider=self.provider,
            campaign_id=payload.campaign_id,
            campaign_name=payload.campaign_name,
            location_slug=payload.location,
            business_date=payload.business_date,
            impressions=payload.impressions,
            clicks=payload.clicks,
            spend=as_money(payload.spend),
            attributed_revenue=as_money(payload.attributed_revenue),
            currency=payload.currency,
        )
