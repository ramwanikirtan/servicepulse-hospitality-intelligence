from __future__ import annotations

from typing import Any

from app.connectors.ads import AdsConnector
from app.connectors.base import as_money
from app.connectors.types import NormalizedAdPerformance
from app.schemas.provider import GoogleAdCampaignPayload


class GoogleAdsConnector(AdsConnector):
    provider = "google_ads"
    path = "/providers/google_ads/campaigns"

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
