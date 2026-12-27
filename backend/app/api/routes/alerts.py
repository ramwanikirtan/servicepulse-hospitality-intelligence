from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.time import default_business_date, ensure_utc, now_utc
from app.models import Alert, Location
from app.schemas.api import AlertResponse

router = APIRouter(tags=["alerts"])


def _alert_response(alert: Alert) -> AlertResponse:
    location = alert.location
    return AlertResponse(
        id=alert.id,
        rule_key=alert.rule_key,
        scope_key=alert.scope_key,
        location=location.slug if location else None,
        location_name=location.name if location else None,
        business_date=alert.business_date,
        severity=alert.severity,
        metric=alert.metric,
        observed_value=alert.observed_value,
        threshold=alert.threshold,
        unit=alert.unit,
        explanation=alert.explanation,
        acknowledged=alert.acknowledged_at is not None,
        acknowledged_at=ensure_utc(alert.acknowledged_at)
        if alert.acknowledged_at
        else None,
        created_at=ensure_utc(alert.created_at),
        updated_at=ensure_utc(alert.updated_at),
    )


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    business_date: date | None = Query(default=None),
    location: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[AlertResponse]:
    target_date = business_date or default_business_date(settings)
    stmt = select(Alert).options(selectinload(Alert.location)).where(
        Alert.business_date == target_date
    )
    if location is not None:
        location_row = db.scalar(select(Location).where(Location.slug == location))
        if location_row is None:
            raise HTTPException(status_code=404, detail=f"Unknown location '{location}'")
        stmt = stmt.where(Alert.location_id == location_row.id)
    if severity is not None:
        stmt = stmt.where(Alert.severity == severity)
    if acknowledged is not None:
        if acknowledged:
            stmt = stmt.where(Alert.acknowledged_at.is_not(None))
        else:
            stmt = stmt.where(Alert.acknowledged_at.is_(None))
    rows = db.scalars(stmt.order_by(Alert.id)).all()
    return [_alert_response(row) for row in rows]


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertResponse)
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db),
) -> AlertResponse:
    stmt = (
        select(Alert)
        .options(selectinload(Alert.location))
        .where(Alert.id == alert_id)
    )
    alert = db.scalar(stmt)
    if alert is None:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
    if alert.acknowledged_at is None:
        alert.acknowledged_at = now_utc()
        db.add(alert)
        db.commit()
        db.refresh(alert)
    return _alert_response(alert)
