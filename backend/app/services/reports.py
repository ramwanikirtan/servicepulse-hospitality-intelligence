from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.constants import PROVIDER_LABELS
from app.core.time import now_utc
from app.models import Alert, DailyReport, DailyReportStatement, Location
from app.services.freshness import sync_freshness
from app.services.metrics import (
    expected_covers_for_date,
    growth_pct,
    reservation_summary_for_date,
    sales_for_date,
)

ACTION_COPY = {
    "revenue_decline": (
        "Review covers, pricing and discounts at {scope} after the revenue decline "
        "versus the same weekday last week."
    ),
    "high_no_show_rate": (
        "Confirm upcoming bookings and consider deposits at {scope} to reduce no-shows."
    ),
    "marketing_inefficiency": (
        "Review campaign budgets and targeting at {scope}; ROAS is below 2.0x."
    ),
    "reservation_pressure": (
        "Check today's staffing and table availability at {scope}; "
        "expected covers exceed capacity."
    ),
    "integration_failure": (
        "Replay the failed {scope} sync and confirm the daily report returns to complete."
    ),
}


@dataclass(frozen=True)
class StatementDraft:
    metric_key: str
    text: str
    metric_value: Decimal | None
    metric_unit: str | None


def refresh_daily_report(
    session: Session,
    business_date: date,
    settings: Settings | None = None,
) -> DailyReport:
    """Build the briefing for one business date, as read on the following morning."""
    settings = settings or get_settings()
    required_sources = settings.required_source_list
    successful_sources, missing_sources = sync_freshness(
        session, business_date, required_sources
    )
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

    drafts = _statement_drafts(
        session,
        business_date,
        required_sources,
        missing_sources,
    )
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


def _format_numeric(value: Decimal | None, unit: str | None) -> str:
    if value is None:
        return "N/A"
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    if unit in ("%", "x"):
        return f"{text}{unit}"
    if unit:
        return f"{text} {unit}"
    return text


def _statement_drafts(
    session: Session,
    business_date: date,
    required_sources: list[str],
    missing_sources: list[str],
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

    locations = list(session.scalars(select(Location).order_by(Location.id)))
    for location in locations:
        location_sales = sales_for_date(session, business_date, location.id)
        location_prior = sales_for_date(session, prior_date, location.id)
        location_growth = growth_pct(
            location_sales.net_revenue_or_none, location_prior.net_revenue_or_none
        )
        if location_sales.has_orders:
            drafts.append(
                StatementDraft(
                    metric_key=f"location_{location.slug}_net_revenue",
                    text=(
                        f"{location.name} net revenue for {business_date.isoformat()} was "
                        f"GBP {location_sales.net_revenue:,.2f} across "
                        f"{location_sales.covers} POS covers."
                    ),
                    metric_value=location_sales.net_revenue,
                    metric_unit="GBP",
                )
            )
        else:
            drafts.append(
                StatementDraft(
                    metric_key=f"location_{location.slug}_net_revenue",
                    text=(
                        f"{location.name} had no POS orders synced for "
                        f"{business_date.isoformat()}; revenue is N/A."
                    ),
                    metric_value=None,
                    metric_unit="GBP",
                )
            )
        if location_growth is not None:
            direction = "down" if location_growth < 0 else "up"
            drafts.append(
                StatementDraft(
                    metric_key=f"location_{location.slug}_revenue_growth",
                    text=(
                        f"{location.name} net revenue was {abs(location_growth):.1f}% "
                        f"{direction} versus the same weekday last week "
                        f"({prior_date.isoformat()})."
                    ),
                    metric_value=Decimal(str(location_growth)),
                    metric_unit="%",
                )
            )
        else:
            drafts.append(
                StatementDraft(
                    metric_key=f"location_{location.slug}_revenue_growth",
                    text=(
                        f"{location.name} net revenue growth versus the same weekday "
                        f"last week ({prior_date.isoformat()}) was N/A."
                    ),
                    metric_value=None,
                    metric_unit="%",
                )
            )

    next_day = business_date + timedelta(days=1)
    if reservation_summary_for_date(session, next_day).total > 0:
        covers = expected_covers_for_date(session, next_day)
        covers_value = Decimal(covers.total)
        covers_text = (
            f"Expected covers for {next_day.isoformat()} are {covers.total} "
            f"(lunch {covers.by_service.get('lunch', 0)}, "
            f"dinner {covers.by_service.get('dinner', 0)})."
        )
    else:
        covers_value = None
        covers_text = (
            f"Expected covers for {next_day.isoformat()} are N/A; "
            f"no reservations have been synced for that date."
        )
    drafts.append(
        StatementDraft(
            metric_key="expected_covers",
            text=covers_text,
            metric_value=covers_value,
            metric_unit="covers",
        )
    )

    synced_count = len(required_sources) - len(missing_sources)
    drafts.append(
        StatementDraft(
            metric_key="data_freshness",
            text=(
                f"Data freshness: {synced_count} of {len(required_sources)} required "
                f"sources synced successfully for {business_date.isoformat()}."
            ),
            metric_value=Decimal(synced_count),
            metric_unit="sources",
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

    relevant_alerts = list(
        session.scalars(
            select(Alert)
            .options(selectinload(Alert.location))
            .where(
                or_(
                    Alert.business_date == business_date,
                    and_(
                        Alert.business_date == next_day,
                        Alert.rule_key == "reservation_pressure",
                    ),
                )
            )
            .order_by(Alert.id)
        )
    )
    alerts = [alert for alert in relevant_alerts if alert.business_date == business_date]
    critical_count = sum(1 for alert in alerts if alert.severity == "critical")
    warning_count = sum(1 for alert in alerts if alert.severity == "warning")
    noun = "alert" if len(alerts) == 1 else "alerts"
    if alerts:
        drafts.append(
            StatementDraft(
                metric_key="alerts_summary",
                text=(
                    f"{len(alerts)} operational {noun} triggered for "
                    f"{business_date.isoformat()} ({critical_count} critical, "
                    f"{warning_count} warning)."
                ),
                metric_value=Decimal(len(alerts)),
                metric_unit="alerts",
            )
        )
    else:
        drafts.append(
            StatementDraft(
                metric_key="alerts_summary",
                text=(
                    f"No operational alerts were triggered for "
                    f"{business_date.isoformat()}."
                ),
                metric_value=Decimal("0"),
                metric_unit="alerts",
            )
        )

    actions: list[StatementDraft] = []
    for alert in relevant_alerts:
        location = alert.location
        scope_label = (
            location.name
            if location is not None
            else PROVIDER_LABELS.get(alert.scope_key, alert.scope_key)
        )
        upcoming = alert.business_date == next_day
        detail = ""
        if alert.observed_value is not None:
            measure = _format_numeric(alert.observed_value, alert.unit)
            threshold = _format_numeric(alert.threshold, alert.unit)
            detail = f" Observed {measure}; threshold {threshold}."
        # A later successful sync resolves a connector failure; the alert stays as history.
        recovered = (
            alert.rule_key == "integration_failure" and alert.scope_key not in missing_sources
        )
        if recovered:
            status_text = "Since recovered."
        elif alert.acknowledged_at is not None:
            status_text = "Acknowledged."
        else:
            status_text = "Open."
        prefix = "upcoming" if upcoming else "alert"
        drafts.append(
            StatementDraft(
                metric_key=f"{prefix}_{alert.rule_key}_{alert.scope_key}",
                text=(
                    f"{alert.severity.capitalize()} alert"
                    f"{f' for {next_day.isoformat()}' if upcoming else ''}: "
                    f"{alert.explanation.rstrip('.')}.{detail} {status_text}"
                ),
                metric_value=alert.observed_value,
                metric_unit=alert.unit,
            )
        )
        # Yesterday's capacity cannot be acted on any more; today's can.
        past_pressure = alert.rule_key == "reservation_pressure" and not upcoming
        if recovered or past_pressure:
            continue
        actions.append(
            StatementDraft(
                metric_key=f"action_{alert.rule_key}_{alert.scope_key}",
                text=ACTION_COPY[alert.rule_key].format(scope=scope_label),
                metric_value=None,
                metric_unit=None,
            )
        )

    if not actions:
        actions.append(
            StatementDraft(
                metric_key="action_none",
                text=(
                    f"No immediate operational actions are required for "
                    f"{business_date.isoformat()}."
                ),
                metric_value=None,
                metric_unit=None,
            )
        )
    return drafts + actions
