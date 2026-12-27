from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ToastRefundPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refund_id: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    created_at: datetime


class ToastOrderPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=160)
    location: str = Field(min_length=1, max_length=64)
    business_date: date
    placed_at: datetime
    service: Literal["lunch", "dinner"]
    covers: int = Field(ge=1)
    gross_sales: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    food_sales: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    beverage_sales: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    discounts: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    tax: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    tips: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    status: Literal["completed"]
    currency: str = Field(min_length=3, max_length=3)
    refunds: list[ToastRefundPayload] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_food_beverage_split(self) -> ToastOrderPayload:
        if self.food_sales + self.beverage_sales != self.gross_sales:
            raise ValueError("food_sales + beverage_sales must equal gross_sales")
        return self

    @model_validator(mode="after")
    def validate_reductions(self) -> ToastOrderPayload:
        if self.discounts > self.gross_sales:
            raise ValueError("discounts cannot exceed gross_sales")
        if sum((refund.amount for refund in self.refunds), Decimal("0")) > self.gross_sales:
            raise ValueError("refunds cannot exceed gross_sales")
        return self


class ReservationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=160)
    location: str = Field(min_length=1, max_length=64)
    business_date: date
    reservation_time: datetime
    service: Literal["lunch", "dinner"]
    party_size: int = Field(ge=1)
    status: Literal["seated", "no_show", "cancelled", "confirmed"]
    source: str = Field(min_length=1, max_length=32)


class GoogleAdCampaignPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str = Field(min_length=1, max_length=160)
    campaign_name: str = Field(min_length=1, max_length=255)
    location: str = Field(min_length=1, max_length=64)
    business_date: date
    impressions: int = Field(ge=0)
    clicks: int = Field(ge=0)
    spend: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    attributed_revenue: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_clicks(self) -> GoogleAdCampaignPayload:
        if self.clicks > self.impressions:
            raise ValueError("clicks cannot exceed impressions")
        return self


class ResyReservationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=160)
    venue: str = Field(min_length=1, max_length=64)
    business_date: date
    starts_at: datetime
    shift: Literal["lunch", "dinner"]
    num_seats: int = Field(ge=1)
    status: Literal["booked", "finished", "no_show", "cancelled"]
    channel: str = Field(min_length=1, max_length=32)


class MetaAdCampaignPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str = Field(min_length=1, max_length=160)
    campaign_name: str = Field(min_length=1, max_length=255)
    location: str = Field(min_length=1, max_length=64)
    business_date: date
    impressions: int = Field(ge=0)
    link_clicks: int = Field(ge=0)
    amount_spent: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    purchase_value: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_clicks(self) -> MetaAdCampaignPayload:
        if self.link_clicks > self.impressions:
            raise ValueError("link_clicks cannot exceed impressions")
        return self


class QuickBooksExpensePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=160)
    location: str = Field(min_length=1, max_length=64)
    business_date: date
    category: Literal["food_cost", "labour", "utilities"]
    vendor: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
