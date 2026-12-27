from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import Settings, get_settings
from app.core.time import default_business_date, ensure_utc
from app.models import DailyReport
from app.schemas.api import DailyReportResponse, DailyReportStatementResponse
from app.services.reports import refresh_daily_report

router = APIRouter(tags=["reports"])


@router.get("/reports/daily", response_model=DailyReportResponse)
def get_daily_report(
    business_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyReportResponse:
    target_date = business_date or default_business_date(settings)
    report = db.scalar(
        select(DailyReport).where(DailyReport.business_date == target_date)
    )
    if report is None:
        raise HTTPException(
            status_code=404,
            detail=f"No daily report generated for {target_date.isoformat()}",
        )
    db.refresh(report, attribute_names=["statements"])
    return DailyReportResponse(
        id=report.id,
        business_date=report.business_date,
        generated_at=ensure_utc(report.generated_at),
        status=report.status,
        required_sources=list(report.required_sources),
        successful_sources=list(report.successful_sources),
        missing_sources=list(report.missing_sources),
        statements=[
            DailyReportStatementResponse(
                position=statement.position,
                metric_key=statement.metric_key,
                text=statement.text,
                metric_value=statement.metric_value,
                metric_unit=statement.metric_unit,
            )
            for statement in report.statements
        ],
    )


@router.post("/reports/generate", response_model=DailyReportResponse)
def generate_daily_report(
    business_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DailyReportResponse:
    target_date = business_date or default_business_date(settings)
    report = refresh_daily_report(
        db,
        target_date,
        demo_date=default_business_date(settings),
        settings=settings,
    )
    db.commit()
    db.refresh(report, attribute_names=["statements"])
    return DailyReportResponse(
        id=report.id,
        business_date=report.business_date,
        generated_at=ensure_utc(report.generated_at),
        status=report.status,
        required_sources=list(report.required_sources),
        successful_sources=list(report.successful_sources),
        missing_sources=list(report.missing_sources),
        statements=[
            DailyReportStatementResponse(
                position=statement.position,
                metric_key=statement.metric_key,
                text=statement.text,
                metric_value=statement.metric_value,
                metric_unit=statement.metric_unit,
            )
            for statement in report.statements
        ],
    )
