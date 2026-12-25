from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import Settings, get_settings


def get_zone(tz_name: str | None = None) -> ZoneInfo:
    return ZoneInfo(tz_name or get_settings().timezone)


def now_utc() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def business_date_for(value: datetime, tz_name: str | None = None) -> date:
    return ensure_utc(value).astimezone(get_zone(tz_name)).date()


def business_today(
    settings: Settings | None = None,
    *,
    now: datetime | None = None,
) -> date:
    """Return DEMO_DATE when configured, otherwise today's date in the business timezone."""
    settings = settings or get_settings()
    if settings.demo_date is not None:
        return settings.demo_date
    moment = ensure_utc(now) if now is not None else now_utc()
    return moment.astimezone(get_zone(settings.timezone)).date()


def default_business_date(
    settings: Settings | None = None,
    *,
    now: datetime | None = None,
) -> date:
    return business_today(settings, now=now) - timedelta(days=1)


def local_to_utc(
    day: date,
    local_time: time,
    tz_name: str | None = None,
    *,
    fold: int = 0,
) -> datetime:
    local = datetime.combine(day, local_time).replace(tzinfo=get_zone(tz_name), fold=fold)
    return local.astimezone(UTC)


def local_midnight_utc(day: date, tz_name: str | None = None) -> datetime:
    return local_to_utc(day, time(0, 0), tz_name)


def local_day_bounds_utc(day: date, tz_name: str | None = None) -> tuple[datetime, datetime]:
    start = local_midnight_utc(day, tz_name)
    end = local_midnight_utc(day + timedelta(days=1), tz_name)
    return start, end


def iso_utc(value: datetime) -> str:
    return ensure_utc(value).isoformat().replace("+00:00", "Z")
