from __future__ import annotations

from datetime import date, time, timedelta

from app.core.time import (
    business_date_for,
    ensure_utc,
    iso_utc,
    local_day_bounds_utc,
    local_midnight_utc,
    local_to_utc,
)


def test_spring_forward_day_is_23_hours_and_converts_correctly() -> None:
    day = date(2026, 3, 29)
    start, end = local_day_bounds_utc(day, "Europe/London")
    assert start == local_to_utc(day, time(0, 0), "Europe/London")
    assert end - start == timedelta(hours=23)

    # 00:30 GMT is still UTC; 02:30 local is BST (UTC+1).
    assert local_to_utc(day, time(0, 30), "Europe/London").isoformat() == (
        "2026-03-29T00:30:00+00:00"
    )
    assert local_to_utc(day, time(2, 30), "Europe/London").isoformat() == (
        "2026-03-29T01:30:00+00:00"
    )
    assert local_to_utc(date(2026, 3, 28), time(2, 30), "Europe/London").isoformat() == (
        "2026-03-28T02:30:00+00:00"
    )


def test_business_date_uses_london_day_not_utc_day() -> None:
    # 23:30 UTC on 29 March is 00:30 BST on 30 March in London.
    late_utc = local_to_utc(date(2026, 3, 30), time(0, 30), "Europe/London")
    assert iso_utc(late_utc) == "2026-03-29T23:30:00Z"
    assert business_date_for(late_utc, "Europe/London") == date(2026, 3, 30)
    assert business_date_for(late_utc, "UTC") == date(2026, 3, 29)


def test_fall_back_ambiguous_hour_uses_fold() -> None:
    day = date(2026, 10, 25)
    start, end = local_day_bounds_utc(day, "Europe/London")
    assert end - start == timedelta(hours=25)

    first_occurrence = local_to_utc(day, time(1, 30), "Europe/London", fold=0)
    second_occurrence = local_to_utc(day, time(1, 30), "Europe/London", fold=1)
    assert iso_utc(first_occurrence) == "2026-10-25T00:30:00Z"
    assert iso_utc(second_occurrence) == "2026-10-25T01:30:00Z"
    assert business_date_for(first_occurrence, "Europe/London") == day
    assert business_date_for(second_occurrence, "Europe/London") == day


def test_naive_datetime_is_treated_as_utc_by_ensure_utc() -> None:
    naive = local_midnight_utc(date(2026, 3, 29), "Europe/London").replace(tzinfo=None)
    assert ensure_utc(naive).isoformat() == "2026-03-29T00:00:00+00:00"
