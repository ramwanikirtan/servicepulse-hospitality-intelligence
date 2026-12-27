from __future__ import annotations

import random
from datetime import date, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.core.constants import LOCATION_TIMEZONES, RESERVATION_FUTURE_DAYS
from app.core.time import iso_utc, local_to_utc

SEED = 20260329
TWO_PLACES = Decimal("0.01")
LOCATION_ORDER = ("mayfair", "soho", "chelsea")
SPEND_PER_COVER = {
    "mayfair": Decimal("52.00"),
    "soho": Decimal("38.00"),
    "chelsea": Decimal("30.00"),
}
RESERVATION_SOURCES = ("website", "phone", "partner", "walk_in")
AD_BASES = {
    "mayfair": {
        "search": (Decimal("320.00"), Decimal("4.8"), Decimal("3.2")),
        "pmax": (Decimal("180.00"), Decimal("5.6"), Decimal("3.0")),
    },
    "soho": {
        "search": (Decimal("200.00"), Decimal("3.2"), Decimal("2.4")),
        "pmax": (Decimal("100.00"), Decimal("3.8"), Decimal("2.3")),
    },
    "chelsea": {
        "search": (Decimal("150.00"), Decimal("1.15"), Decimal("2.1")),
        "pmax": (Decimal("70.00"), Decimal("1.35"), Decimal("2.0")),
    },
}
CAMPAIGN_LABELS = {
    "search": "Search",
    "pmax": "Performance Max",
}
META_AD_BASES = {
    "mayfair": (Decimal("140.00"), Decimal("4.2"), Decimal("1.8")),
    "soho": (Decimal("110.00"), Decimal("3.0"), Decimal("1.4")),
    "chelsea": (Decimal("60.00"), Decimal("1.40"), Decimal("1.3")),
}
# Typical daily cost per location: category -> (vendor, amount for Mayfair, Soho, Chelsea)
EXPENSE_BASES = {
    "food_cost": ("Harbour Lane Produce", (Decimal("980"), Decimal("720"), Decimal("540"))),
    "labour": ("Payroll", (Decimal("1450"), Decimal("1050"), Decimal("820"))),
    "utilities": ("Thameside Energy", (Decimal("130"), Decimal("95"), Decimal("75"))),
}
HISTORY_DAYS = 90


def _money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _local_time(hour: int, minute: int = 0) -> time:
    return time(hour=hour, minute=minute)


def _order_net(order: dict[str, Any]) -> Decimal:
    gross = Decimal(order["gross_sales"])
    discounts = Decimal(order["discounts"])
    refunds = sum((Decimal(refund["amount"]) for refund in order["refunds"]), Decimal("0"))
    return gross - discounts - refunds


def history_dates(demo_date: date, days: int = HISTORY_DAYS) -> list[date]:
    start = demo_date - timedelta(days=days)
    return [start + timedelta(days=offset) for offset in range(days)]


def generate_dataset(demo_date: date, days: int = HISTORY_DAYS, seed: int = SEED) -> dict[str, Any]:
    rng = random.Random(seed)
    dates = history_dates(demo_date, days)
    orders_by_day: dict[date, list[dict[str, Any]]] = {}
    campaigns: list[dict[str, Any]] = []
    reservations: list[dict[str, Any]] = []

    for day in dates:
        orders_by_day[day] = []
        for location in LOCATION_ORDER:
            orders_by_day[day].extend(_generate_orders(rng, day, location))
            campaigns.extend(_generate_campaigns(rng, day, location))
            reservations.extend(_generate_history_reservations(rng, day, location, demo_date))

    _apply_chelsea_revenue_dip(orders_by_day, demo_date)

    today = demo_date
    for offset in range(RESERVATION_FUTURE_DAYS + 1):
        day = today + timedelta(days=offset)
        for location in LOCATION_ORDER:
            reservations.extend(_generate_future_reservations(rng, day, location, demo_date))

    orders = [order for day in dates for order in orders_by_day[day]]
    return {
        "toast": {"orders": orders},
        "opentable": {"reservations": reservations},
        "google_ads": {"campaigns": campaigns},
        **_generate_additional_providers(demo_date, dates, seed),
    }


def _generate_additional_providers(
    demo_date: date, dates: list[date], seed: int
) -> dict[str, Any]:
    """Resy, Meta Ads and QuickBooks.

    Each uses its own random stream, so adding a provider never changes the
    data (or the demo scenarios) generated for the others.
    """
    resy_rng = random.Random(f"{seed}-resy")
    meta_rng = random.Random(f"{seed}-meta_ads")
    quickbooks_rng = random.Random(f"{seed}-quickbooks")
    booking_dates = dates + [
        demo_date + timedelta(days=offset) for offset in range(RESERVATION_FUTURE_DAYS + 1)
    ]
    return {
        "resy": {
            "reservations": [
                row
                for day in booking_dates
                for location in LOCATION_ORDER
                for row in _generate_resy_reservations(resy_rng, day, location, demo_date)
            ]
        },
        "meta_ads": {
            "campaigns": [
                _generate_meta_campaign(meta_rng, day, location)
                for day in dates
                for location in LOCATION_ORDER
            ]
        },
        "quickbooks": {
            "expenses": [
                row
                for day in dates
                for location in LOCATION_ORDER
                for row in _generate_expenses(quickbooks_rng, day, location)
            ]
        },
    }


def _generate_resy_reservations(
    rng: random.Random, day: date, location: str, demo_date: date
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for shift, start_hour, end_hour in (("lunch", 12, 14), ("dinner", 18, 21)):
        for _ in range(rng.randint(1, 3)):
            starts_at = local_to_utc(
                day,
                _local_time(rng.randint(start_hour, end_hour), rng.choice([0, 15, 30, 45])),
                LOCATION_TIMEZONES[location],
            )
            status = "finished" if day < demo_date else "booked"
            if rng.random() < 0.08:
                status = "cancelled"
            rows.append(
                {
                    "id": f"resy-{location}-{day.isoformat()}-{len(rows) + 1:03d}",
                    "venue": location,
                    "business_date": day.isoformat(),
                    "starts_at": iso_utc(starts_at),
                    "shift": shift,
                    "num_seats": rng.choice([2, 2, 3, 4]),
                    "status": status,
                    "channel": rng.choice(["resy_app", "website"]),
                }
            )
    return rows


def _generate_meta_campaign(rng: random.Random, day: date, location: str) -> dict[str, Any]:
    base_spend, base_roas, base_cpc = META_AD_BASES[location]
    spend = _money(base_spend * Decimal(str(round(rng.uniform(0.90, 1.10), 2))))
    clicks = max(1, int(spend / base_cpc))
    return {
        "campaign_id": f"meta-{location}-social",
        "campaign_name": f"{location.title()} Social",
        "location": location,
        "business_date": day.isoformat(),
        "impressions": clicks * rng.randint(40, 70),
        "link_clicks": clicks,
        "amount_spent": str(spend),
        "purchase_value": str(
            _money(spend * base_roas * Decimal(str(round(rng.uniform(0.92, 1.08), 2))))
        ),
        "currency": "GBP",
    }


def _generate_expenses(rng: random.Random, day: date, location: str) -> list[dict[str, Any]]:
    position = LOCATION_ORDER.index(location)
    return [
        {
            "id": f"qb-{location}-{day.isoformat()}-{category}",
            "location": location,
            "business_date": day.isoformat(),
            "category": category,
            "vendor": vendor,
            "amount": str(
                _money(amounts[position] * Decimal(str(round(rng.uniform(0.9, 1.1), 2))))
            ),
            "currency": "GBP",
        }
        for category, (vendor, amounts) in EXPENSE_BASES.items()
    ]


def _generate_orders(rng: random.Random, day: date, location: str) -> list[dict[str, Any]]:
    weekend = Decimal("1.15") if day.weekday() in (4, 5) else Decimal("1.00")
    base_per_cover = SPEND_PER_COVER[location]
    orders: list[dict[str, Any]] = []
    index = 0
    for service, count_range, start_hour, end_hour in (
        ("lunch", (7, 10), 12, 15),
        ("dinner", (10, 14), 18, 23),
    ):
        count = rng.randint(*count_range)
        for _ in range(count):
            index += 1
            covers = rng.choices([1, 2, 3, 4, 5, 6], weights=[5, 30, 25, 22, 10, 8])[0]
            service_factor = Decimal("0.78") if service == "lunch" else Decimal("1.05")
            variation = Decimal(str(round(rng.uniform(0.85, 1.25), 2)))
            gross = _money(base_per_cover * covers * service_factor * variation * weekend)
            gross = max(gross, Decimal("10.00"))
            food_ratio = Decimal("0.72") if service == "lunch" else Decimal("0.65")
            food_sales = _money(gross * food_ratio)
            beverage_sales = gross - food_sales
            discount_rate = (
                Decimal(str(round(rng.uniform(0.05, 0.15), 2)))
                if rng.random() < 0.25
                else Decimal("0.00")
            )
            discounts = _money(gross * discount_rate)
            tax = _money(gross * Decimal("0.20"))
            tips = (
                _money(gross * Decimal(str(round(rng.uniform(0.02, 0.08), 2))))
                if rng.random() < 0.6
                else Decimal("0.00")
            )
            hour = rng.randint(start_hour, end_hour - 1)
            minute = rng.choice([0, 10, 15, 20, 30, 40, 45, 50])
            placed_at = local_to_utc(day, _local_time(hour, minute), LOCATION_TIMEZONES[location])
            external_id = f"toast-{location}-{day.isoformat()}-{index:03d}"
            refunds: list[dict[str, Any]] = []
            if rng.random() < 0.06:
                refund_amount = min(
                    max(
                        _money(gross * Decimal(str(round(rng.uniform(0.25, 1.0), 2)))),
                        Decimal("5.00"),
                    ),
                    gross,
                )
                if rng.random() < 0.5:
                    refund_time = local_to_utc(
                        day, _local_time(23, 30), LOCATION_TIMEZONES[location]
                    )
                else:
                    refund_time = local_to_utc(
                        day + timedelta(days=1),
                        _local_time(10, 15),
                        LOCATION_TIMEZONES[location],
                    )
                refunds.append(
                    {
                        "refund_id": f"re-{external_id}-01",
                        "amount": str(refund_amount),
                        "created_at": iso_utc(refund_time),
                    }
                )
            orders.append(
                {
                    "id": external_id,
                    "location": location,
                    "business_date": day.isoformat(),
                    "placed_at": iso_utc(placed_at),
                    "service": service,
                    "covers": covers,
                    "gross_sales": str(gross),
                    "food_sales": str(food_sales),
                    "beverage_sales": str(beverage_sales),
                    "discounts": str(discounts),
                    "tax": str(tax),
                    "tips": str(tips),
                    "status": "completed",
                    "currency": "GBP",
                    "refunds": refunds,
                }
            )
    return orders


def _generate_campaigns(rng: random.Random, day: date, location: str) -> list[dict[str, Any]]:
    weekend = Decimal("1.10") if day.weekday() in (4, 5) else Decimal("1.00")
    rows: list[dict[str, Any]] = []
    for campaign_type in ("search", "pmax"):
        base_spend, base_roas, base_cpc = AD_BASES[location][campaign_type]
        spend_variation = Decimal(str(round(rng.uniform(0.90, 1.10), 2)))
        roas_variation = Decimal(str(round(rng.uniform(0.92, 1.08), 2)))
        spend = _money(base_spend * spend_variation * weekend)
        clicks = max(1, int(spend / base_cpc))
        impressions = clicks * rng.randint(22, 35)
        attributed = _money(spend * base_roas * roas_variation)
        rows.append(
            {
                "campaign_id": f"gads-{location}-{campaign_type}",
                "campaign_name": f"{location.title()} {CAMPAIGN_LABELS[campaign_type]}",
                "location": location,
                "business_date": day.isoformat(),
                "impressions": impressions,
                "clicks": clicks,
                "spend": str(spend),
                "attributed_revenue": str(attributed),
                "currency": "GBP",
            }
        )
    return rows


def _reservation_row(
    location: str,
    day: date,
    index: int,
    service: str,
    hour: int,
    minute: int,
    party_size: int,
    status: str,
    source: str,
) -> dict[str, Any]:
    reserved_at = local_to_utc(day, _local_time(hour, minute), LOCATION_TIMEZONES[location])
    return {
        "id": f"ot-{location}-{day.isoformat()}-{index:03d}",
        "location": location,
        "business_date": day.isoformat(),
        "reservation_time": iso_utc(reserved_at),
        "service": service,
        "party_size": party_size,
        "status": status,
        "source": source,
    }


def _generate_history_reservations(
    rng: random.Random, day: date, location: str, demo_date: date
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    index = 0
    for service, count_range, start_hour, end_hour in (
        ("lunch", (8, 10), 12, 14),
        ("dinner", (10, 14), 18, 21),
    ):
        count = rng.randint(*count_range)
        for _ in range(count):
            index += 1
            party_size = rng.choices([2, 3, 4, 5, 6, 8], weights=[25, 18, 30, 12, 10, 5])[0]
            hour = rng.randint(start_hour, end_hour)
            minute = rng.choice([0, 15, 30, 45])
            source = rng.choice(RESERVATION_SOURCES)
            entries.append(
                {
                    "service": service,
                    "hour": hour,
                    "minute": minute,
                    "party_size": party_size,
                    "source": source,
                    "status": "seated",
                }
            )

    for entry in entries:
        if rng.random() < 0.08:
            entry["status"] = "cancelled"

    non_cancelled = [entry for entry in entries if entry["status"] != "cancelled"]
    recent_soho = location == "soho" and day >= demo_date - timedelta(days=6)
    if recent_soho:
        no_show_count = 4 if len(non_cancelled) >= 4 else len(non_cancelled)
    else:
        no_show_count = 1 if len(non_cancelled) >= 22 and rng.random() < 0.2 else 0
    for entry in rng.sample(non_cancelled, k=no_show_count):
        entry["status"] = "no_show"

    return [
        _reservation_row(
            location,
            day,
            position + 1,
            entry["service"],
            entry["hour"],
            entry["minute"],
            entry["party_size"],
            entry["status"],
            entry["source"],
        )
        for position, entry in enumerate(entries)
    ]


def _generate_future_reservations(
    rng: random.Random, day: date, location: str, demo_date: date
) -> list[dict[str, Any]]:
    if day == demo_date and location == "mayfair":
        return _mayfair_demo_day_reservations(day)
    rows: list[dict[str, Any]] = []
    index = 0
    for service, count_range, start_hour, end_hour in (
        ("lunch", (6, 9), 12, 14),
        ("dinner", (9, 12), 18, 21),
    ):
        count = rng.randint(*count_range)
        for _ in range(count):
            index += 1
            party_size = rng.choices([2, 3, 4, 5, 6], weights=[28, 20, 28, 14, 10])[0]
            status = "cancelled" if rng.random() < 0.08 else "confirmed"
            rows.append(
                _reservation_row(
                    location,
                    day,
                    index,
                    service,
                    rng.randint(start_hour, end_hour),
                    rng.choice([0, 15, 30, 45]),
                    party_size,
                    status,
                    rng.choice(RESERVATION_SOURCES),
                )
            )
    return rows


def _mayfair_demo_day_reservations(day: date) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    index = 0
    lunch_parties = [(4, 12, 30), (4, 13, 0), (6, 13, 30), (4, 12, 45), (8, 13, 15)]
    for party, hour, minute in lunch_parties:
        index += 1
        rows.append(
            _reservation_row(
                "mayfair",
                day,
                index,
                "lunch",
                hour,
                minute,
                party,
                "confirmed",
                "website",
            )
        )
    dinner_parties = [
        (16, 18, 0),
        (16, 18, 30),
        (16, 19, 0),
        (16, 19, 15),
        (16, 19, 30),
        (16, 20, 0),
        (12, 20, 15),
        (12, 20, 30),
        (10, 21, 0),
        (10, 21, 15),
    ]
    for party, hour, minute in dinner_parties:
        index += 1
        rows.append(
            _reservation_row(
                "mayfair",
                day,
                index,
                "dinner",
                hour,
                minute,
                party,
                "confirmed",
                "partner" if party >= 12 else "website",
            )
        )
    index += 1
    rows.append(
        _reservation_row(
            "mayfair",
            day,
            index,
            "dinner",
            21,
            30,
            16,
            "cancelled",
            "phone",
        )
    )
    return rows


def _apply_chelsea_revenue_dip(
    orders_by_day: dict[date, list[dict[str, Any]]],
    demo_date: date,
) -> None:
    yesterday = demo_date - timedelta(days=1)
    prior_week = yesterday - timedelta(days=7)
    if yesterday not in orders_by_day or prior_week not in orders_by_day:
        return
    prior_orders = [order for order in orders_by_day[prior_week] if order["location"] == "chelsea"]
    prior_net = sum((_order_net(order) for order in prior_orders), Decimal("0"))
    if prior_net <= 0:
        return
    current_orders = [order for order in orders_by_day[yesterday] if order["location"] == "chelsea"]
    current_net = sum((_order_net(order) for order in current_orders), Decimal("0"))
    if current_net <= 0:
        return
    factor = (prior_net * Decimal("0.70")) / current_net
    for order in current_orders:
        new_gross = _money(Decimal(order["gross_sales"]) * factor)
        new_food = min(
            new_gross,
            max(Decimal("0.00"), _money(Decimal(order["food_sales"]) * factor)),
        )
        order["gross_sales"] = str(new_gross)
        order["food_sales"] = str(new_food)
        order["beverage_sales"] = str(new_gross - new_food)
        order["discounts"] = str(_money(Decimal(order["discounts"]) * factor))
        order["tax"] = str(_money(Decimal(order["tax"]) * factor))
        order["tips"] = str(_money(Decimal(order["tips"]) * factor))
        for refund in order["refunds"]:
            refund["amount"] = str(_money(Decimal(refund["amount"]) * factor))
