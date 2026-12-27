from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.time import business_today
from app.schemas.api import OverviewResponse
from app.services.overview import UnknownLocationError, build_overview

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=OverviewResponse)
def get_overview(
    business_date: date | None = Query(default=None),
    location: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OverviewResponse:
    demo_date = business_today(settings)
    target_date = business_date or (demo_date - timedelta(days=1))
    try:
        return build_overview(
            db,
            target_date,
            location_slug=location,
            settings=settings,
            demo_date=demo_date,
        )
    except UnknownLocationError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown location '{exc.args[0]}'") from exc
