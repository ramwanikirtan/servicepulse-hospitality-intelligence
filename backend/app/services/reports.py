from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.time import now_utc
from app.models import DailyReport, DailyReportStatement, SyncRun
from app.services.metrics import expected_covers_for_date, growth_pct, sales_for_date


@dataclass(frozen=True)
class StatementDraft:
    metric_key: str
    text: str
    metric_value: Decimal | None
    metric_unit: str | None


def refresh_daily_report(
    session: Session,
    business_date: date,
    demo_date: date | None = None,
    settings: Settings | None = None,
) -> DailyReport:
    settings = settings or get_settings()
    required_sources = settings.required_source_list
    runs = session.execute(
        select(SyncRun.provider, SyncRun.status).where(SyncRun.business_date == business_date)
    ).all()
    successful_sources = sorted({provider for provider, status in runs if status == "success"})
    missing_sources = [source for source in required_sources if source not in successful_sources]
    status = "incomplete" if missing_sources else "complete"

    report = session.scalar(select(DailyReport).where(DailyReport.business_date == business_date))
    if report is None:
        report = DailyReport(business_date=business_date)
        session.add(report)
    report.generated_at = now_utc()
    report.status = status
    report.required_sources = list(required_sources)
    report.successful_sources = successful_sources
    report.missing_sources = missing_sources
    session.flush()

    drafts = _statement_drafts(session, business_date, missing_sources)
    report.statements.clear()
    session.flush()
    for position, draft in enumerate(drafts):
        report.statements.append(
            DailyReportStatement(
                position=position,
                metric_key=draft.metric_key,
                text=draft.text,
                metric_value=draft.metric_value,
                metric_unit=draft.metric_unit,
            )
        )
    session.flush()
    return report


def _statement_drafts(
    session: Session, business_date: date, missing_sources: list[str]
) -> list[StatementDraft]:
    drafts: list[StatementDraft] = []
    prior_date = business_date - timedelta(days=7)
    sales = sales_for_date(session, business_date)
    prior_sales = sales_for_date(session, prior_date)
    growth = growth_pct(sales.net_revenue_or_none, prior_sales.net_revenue_or_none)

    if sales.has_orders:
        drafts.append(
            StatementDraft(
                metric_key="group_net_revenue",
                text=(
                    f"Group net revenue for {business_date.isoformat()} was "
                    f"GBP {sales.net_revenue:,.2f} across {sales.covers} POS covers."
                ),
                metric_value=sales.net_revenue,
                metric_unit="GBP",
            )
        )
        if growth is not None:
            direction = "down" if growth < 0 else "up"
            drafts.append(
                StatementDraft(
                    metric_key="group_revenue_growth",
                    text=(
                        f"Group net revenue was {abs(growth):.1f}% {direction} versus "
                        f"the same weekday last week ({prior_date.isoformat()})."
                    ),
                    metric_value=Decimal(str(growth)),
                    metric_unit="%",
                )
            )
        else:
            drafts.append(
                StatementDraft(
                    metric_key="group_revenue_growth",
                    text=(
                        f"Group net revenue growth versus the same weekday last week "
                        f"({prior_date.isoformat()}) was N/A (no prior-week comparison)."
                    ),
                    metric_value=None,
                    metric_unit="%",
                )
            )
    else:
        drafts.append(
            StatementDraft(
                metric_key="group_net_revenue",
                text=(
                    f"No POS orders were synced for {business_date.isoformat()}; revenue is N/A."
                ),
                metric_value=None,
                metric_unit="GBP",
            )
        )

    covers = expected_covers_for_date(session, business_date)
    drafts.append(
        StatementDraft(
            metric_key="expected_covers",
            text=(
                f"Expected covers for {business_date.isoformat()} are {covers.total} "
                f"(lunch {covers.by_service.get('lunch', 0)}, "
                f"dinner {covers.by_service.get('dinner', 0)})."
            ),
            metric_value=Decimal(covers.total),
            metric_unit="covers",
        )
    )
    for source in missing_sources:
        drafts.append(
            StatementDraft(
                metric_key=f"missing_source_{source}",
                text=(
                    f"{source} has no successful sync for {business_date.isoformat()}; "
                    f"this report is incomplete."
                ),
                metric_value=None,
                metric_unit=None,
            )
        )
    return drafts
