from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.time import default_business_date
from app.models import Location
from app.schemas.api import MarketingResponse, ReservationResponse, RevenueResponse
from app.services.analytics import (
    build_marketing_response,
    build_reservation_response,
    build_revenue_response,
)

router = APIRouter(tags=["analytics"])


def resolve_location_id(
    db: Session, location: str | None
) -> int | None:
    if location is None:
        return None
    row = db.scalar(select(Location).where(Location.slug == location))
    if row is None:
        raise HTTPException(status_code=404, detail=f"Unknown location '{location}'")
    return row.id


@router.get("/revenue", response_model=RevenueResponse)
def get_revenue(
    business_date: date | None = Query(default=None),
    location: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RevenueResponse:
    target_date = business_date or default_business_date(settings)
    location_id = resolve_location_id(db, location)
    return build_revenue_response(db, target_date, location_id, settings)


@router.get("/reservations", response_model=ReservationResponse)
def get_reservations(
    business_date: date | None = Query(default=None),
    location: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReservationResponse:
    target_date = business_date or default_business_date(settings)
    location_id = resolve_location_id(db, location)
    return build_reservation_response(db, target_date, location_id, settings)


@router.get("/marketing", response_model=MarketingResponse)
def get_marketing(
    business_date: date | None = Query(default=None),
    location: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MarketingResponse:
    target_date = business_date or default_business_date(settings)
    location_id = resolve_location_id(db, location)
    return build_marketing_response(db, target_date, location_id, settings)
