"""Each alert rule: silent at its threshold, triggered just past it."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from app.models import AdPerformance, Location, Order, Reservation, SyncRun
from app.services.alerts import AlertCandidate, build_alert_candidates
from sqlalchemy import select
from sqlalchemy.orm import Session

DAY = date(2026, 3, 27)
NOON = datetime(2026, 3, 27, 12, 0, tzinfo=UTC)


def _chelsea_id(session: Session) -> int:
    return session.scalar(select(Location.id).where(Location.slug == "chelsea"))


def _triggered(session: Session) -> list[AlertCandidate]:
    session.commit()
    return build_alert_candidates(session, DAY)


def _add_order(session: Session, day: date, gross: str) -> None:
    session.add(
        Order(
            provider="toast",
            external_id=f"order-{day}",
            location_id=_chelsea_id(session),
            business_date=day,
            placed_at=NOON - (DAY - day),
            service="lunch",
            covers=2,
            gross_sales=Decimal(gross),
        )
    )


def _add_reservations(
    session: Session, count: int, *, status: str, party_size: int = 2, service: str = "dinner"
) -> None:
    for index in range(count):
        session.add(
            Reservation(
                provider="opentable",
                external_id=f"{status}-{service}-{index}",
                location_id=_chelsea_id(session),
                business_date=DAY,
                service=service,
                reserved_at=NOON,
                party_size=party_size,
                status=status,
                source="website",
            )
        )


@pytest.mark.parametrize(("current", "expected"), [("85.00", []), ("84.90", ["revenue_decline"])])
def test_revenue_decline_needs_more_than_15_percent(
    db_session: Session, current: str, expected: list[str]
) -> None:
    _add_order(db_session, DAY - timedelta(days=7), "100.00")
    _add_order(db_session, DAY, current)
    alerts = _triggered(db_session)
    assert [alert.rule_key for alert in alerts] == expected
    if alerts:
        assert alerts[0].severity == "critical"
        assert alerts[0].observed_value == Decimal("-15.1")
        assert alerts[0].threshold == Decimal("-15.0")


def test_revenue_decline_is_silent_without_a_prior_week(db_session: Session) -> None:
    _add_order(db_session, DAY, "10.00")
    assert _triggered(db_session) == []


@pytest.mark.parametrize(("no_shows", "expected"), [(1, []), (2, ["high_no_show_rate"])])
def test_high_no_show_rate_needs_more_than_5_percent_of_eligible(
    db_session: Session, no_shows: int, expected: list[str]
) -> None:
    _add_reservations(db_session, 20 - no_shows, status="seated")
    _add_reservations(db_session, no_shows, status="no_show")
    _add_reservations(db_session, 5, status="cancelled")
    alerts = _triggered(db_session)
    assert [alert.rule_key for alert in alerts] == expected
    if alerts:
        assert alerts[0].observed_value == Decimal("10.0")


@pytest.mark.parametrize(("extra", "expected"), [(0, []), (1, ["reservation_pressure"])])
def test_reservation_pressure_compares_each_service_with_capacity(
    db_session: Session, extra: int, expected: list[str]
) -> None:
    # Chelsea seats 65. A full lunch plus a full dinner is not pressure on its own.
    _add_reservations(db_session, 1, status="confirmed", party_size=65, service="lunch")
    _add_reservations(db_session, 1, status="confirmed", party_size=65 + extra)
    _add_reservations(db_session, 1, status="cancelled", party_size=40)
    alerts = _triggered(db_session)
    assert [alert.rule_key for alert in alerts] == expected
    if alerts:
        assert alerts[0].observed_value == Decimal(66)
        assert alerts[0].threshold == Decimal(65)
        assert "dinner" in alerts[0].explanation


@pytest.mark.parametrize(
    ("attributed", "expected"), [("200.00", []), ("199.00", ["marketing_inefficiency"])]
)
def test_marketing_inefficiency_needs_roas_below_2(
    db_session: Session, attributed: str, expected: list[str]
) -> None:
    db_session.add(
        AdPerformance(
            provider="google_ads",
            campaign_id="c-1",
            campaign_name="Chelsea Search",
            location_id=_chelsea_id(db_session),
            business_date=DAY,
            impressions=1000,
            clicks=50,
            spend=Decimal("100.00"),
            attributed_revenue=Decimal(attributed),
        )
    )
    alerts = _triggered(db_session)
    assert [alert.rule_key for alert in alerts] == expected
    if alerts:
        assert alerts[0].observed_value == Decimal("1.99")


@pytest.mark.parametrize(
    ("status", "expected"),
    [("success", []), ("running", []), ("failed", ["integration_failure"])],
)
def test_integration_failure_needs_a_failed_run(
    db_session: Session, status: str, expected: list[str]
) -> None:
    db_session.add(
        SyncRun(
            run_group_id="group",
            provider="toast",
            business_date=DAY,
            trigger="test",
            status=status,
            started_at=NOON,
            error_message="HTTP 500 after 3 attempts" if status == "failed" else None,
        )
    )
    alerts = _triggered(db_session)
    assert [alert.rule_key for alert in alerts] == expected
    if alerts:
        assert alerts[0].scope_key == "toast"
        assert alerts[0].severity == "critical"
        assert "HTTP 500 after 3 attempts" in alerts[0].explanation
