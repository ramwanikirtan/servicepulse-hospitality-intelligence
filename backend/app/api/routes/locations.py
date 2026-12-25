from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Location
from app.schemas.api import LocationResponse

router = APIRouter(tags=["locations"])


@router.get("/locations", response_model=list[LocationResponse])
def list_locations(db: Session = Depends(get_db)) -> list[LocationResponse]:
    locations = db.scalars(select(Location).order_by(Location.id)).all()
    return [
        LocationResponse(
            slug=location.slug,
            name=location.name,
            capacity=location.capacity,
            timezone=location.timezone,
        )
        for location in locations
    ]
