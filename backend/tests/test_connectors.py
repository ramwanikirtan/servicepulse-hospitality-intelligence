from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from app.connectors.base import BaseConnector
from app.connectors.errors import ConnectorError, PayloadValidationError
from app.connectors.google_ads import GoogleAdsConnector
from app.connectors.opentable import OpenTableConnector
from app.connectors.toast import ToastConnector
from app.connectors.types import NormalizedAdPerformance, NormalizedOrder, NormalizedReservation
from app.core.config import Settings


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,
        "demo_date": date(2026, 3, 29),
        "mock_base_url": "http://mock",
        "connector_max_attempts": 3,
        "connector_backoff_seconds": 0.0,
        "connector_max_backoff_seconds": 0.0,
        "connector_page_size": 2,
        "connector_max_pages": 10,
        "http_timeout_seconds": 1.0,
    }
    values.update(overrides)
    return Settings(**values)


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://mock")


def toast_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": "toast-1",
        "location": "soho",
        "business_date": "2026-03-28",
        "placed_at": "2026-03-28T12:15:00Z",
        "service": "lunch",
        "covers": 4,
        "gross_sales": "120.00",
        "food_sales": "80.00",
        "beverage_sales": "40.00",
        "discounts": "10.00",
        "tax": "24.00",
        "tips": "6.00",
        "status": "completed",
        "currency": "GBP",
        "refunds": [
            {
                "refund_id": "refund-1",
                "amount": "20.00",
                "created_at": "2026-03-29T09:00:00Z",
            }
        ],
    }
    payload.update(overrides)
    return payload


def reservation_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": "res-1",
        "location": "mayfair",
        "business_date": "2026-03-28",
        "reservation_time": "2026-03-28T19:30:00Z",
        "service": "dinner",
        "party_size": 4,
        "status": "seated",
        "source": "website",
    }
    payload.update(overrides)
    return payload


def ads_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "campaign_id": "gads-chelsea-search",
        "campaign_name": "Chelsea Search",
        "location": "chelsea",
        "business_date": "2026-03-28",
        "impressions": 1000,
        "clicks": 50,
        "spend": "100.00",
        "attributed_revenue": "125.50",
        "currency": "GBP",
    }
    payload.update(overrides)
    return payload


def test_toast_normalizes_order_and_refund() -> None:
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    record = connector.normalize(toast_payload())
    assert isinstance(record, NormalizedOrder)
    assert record.external_id == "toast-1"
    assert record.location_slug == "soho"
    assert record.business_date == date(2026, 3, 28)
    assert record.gross_sales == Decimal("120.00")
    assert record.food_sales == Decimal("80.00")
    assert record.beverage_sales == Decimal("40.00")
    assert len(record.refunds) == 1
    assert record.refunds[0].amount == Decimal("20.00")
    assert record.refunds[0].refunded_at.isoformat() == "2026-03-29T09:00:00+00:00"


def test_toast_dst_conversion_accepts_next_london_day() -> None:
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    payload = toast_payload(
        business_date="2026-03-30",
        placed_at="2026-03-29T23:30:00Z",
        refunds=[],
    )
    record = connector.normalize(payload)
    assert record.business_date == date(2026, 3, 30)
    assert record.placed_at.isoformat() == "2026-03-29T23:30:00+00:00"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"currency": "USD"}, "unsupported currency"),
        ({"location": "paris"}, "unknown location"),
        (
            {"business_date": "2026-03-28", "placed_at": "2026-03-29T00:30:00Z"},
            "does not match Europe/London date",
        ),
        ({"placed_at": "2026-03-28T12:15:00"}, "must include a timezone"),
        ({"gross_sales": "12.345"}, "invalid"),
        (
            {"food_sales": "70.00", "beverage_sales": "40.00"},
            "must equal gross_sales",
        ),
        ({"food_sales": "-1.00", "beverage_sales": "121.00"}, "invalid"),
        ({"food_sales": "130.00", "beverage_sales": "-10.00"}, "invalid"),
        ({"service": "brunch"}, "invalid"),
        ({"covers": 0}, "invalid"),
        ({"extra_field": "nope"}, "invalid"),
    ],
)
def test_toast_validation_rejections(overrides: dict[str, Any], message: str) -> None:
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    with pytest.raises(PayloadValidationError, match=message):
        connector.normalize(toast_payload(**overrides))


@pytest.mark.parametrize("missing_field", ["food_sales", "beverage_sales"])
def test_toast_rejects_missing_food_or_beverage_sales(missing_field: str) -> None:
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    payload = toast_payload()
    payload.pop(missing_field)
    with pytest.raises(PayloadValidationError, match=f"invalid at {missing_field}"):
        connector.normalize(payload)


def test_toast_normalizer_rejects_duplicate_refund_ids_and_missing_timezone() -> None:
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    duplicate = toast_payload()
    duplicate["refunds"] = [duplicate["refunds"][0], dict(duplicate["refunds"][0])]
    with pytest.raises(PayloadValidationError, match="duplicate refund id"):
        connector.normalize(duplicate)
    no_tz = toast_payload(
        refunds=[{"refund_id": "r", "amount": "1.00", "created_at": "2026-03-29T09:00:00"}]
    )
    with pytest.raises(PayloadValidationError, match="refund.created_at"):
        connector.normalize(no_tz)


def test_pagination_collects_all_pages_for_toast() -> None:
    pages = {
        None: {"items": [toast_payload(id="a"), toast_payload(id="b")], "next_cursor": "2"},
        "2": {"items": [toast_payload(id="c")], "next_cursor": None},
    }
    seen_cursors: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        cursor = request.url.params.get("cursor")
        seen_cursors.append(cursor)
        assert request.url.params["business_date"] == "2026-03-28"
        assert request.url.params["limit"] == "2"
        return httpx.Response(200, json=pages[cursor], request=request)

    with make_client(handler) as client:
        result = ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert [record.external_id for record in result.records] == ["a", "b", "c"]
    assert result.pages_fetched == 2
    assert result.attempts == 2
    assert seen_cursors == [None, "2"]


def test_toast_fetch_rejects_duplicate_ids_and_wrong_date() -> None:
    duplicate = {"items": [toast_payload(), toast_payload()], "next_cursor": None}
    with make_client(
        lambda request: httpx.Response(200, json=duplicate, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="duplicate order id"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    wrong_day = {
        "items": [toast_payload(business_date="2026-03-27", placed_at="2026-03-27T12:00:00Z")],
        "next_cursor": None,
    }
    with make_client(
        lambda request: httpx.Response(200, json=wrong_day, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="does not match requested"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_retry_500_then_success() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 2:
            return httpx.Response(500, json={"detail": "boom"}, request=request)
        return httpx.Response(
            200, json={"items": [toast_payload()], "next_cursor": None}, request=request
        )

    with make_client(handler) as client:
        result = ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert len(result.records) == 1
    assert result.attempts == 2
    assert calls["count"] == 2


def test_retry_429_respects_retry_after_then_succeeds() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                429, json={"detail": "slow down"}, headers={"Retry-After": "0"}, request=request
            )
        return httpx.Response(
            200, json={"items": [toast_payload()], "next_cursor": None}, request=request
        )

    with make_client(handler) as client:
        result = ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert len(result.records) == 1
    assert result.attempts == 2


def test_retry_exhaustion_raises_connector_error_with_attempts() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(500, json={"detail": "still down"}, request=request)

    with make_client(handler) as client:
        with pytest.raises(ConnectorError, match=r"HTTP 500 after 3 attempts") as exc_info:
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert exc_info.value.attempts == 3
    assert calls["count"] == 3


def test_retry_exhaustion_on_429() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, json={"detail": "rate limited"}, headers={"Retry-After": "0"}, request=request
        )

    with make_client(handler) as client:
        with pytest.raises(ConnectorError, match=r"HTTP 429 after 3 attempts"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_retry_network_error_then_failure() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        raise httpx.ConnectError("connection refused", request=request)

    with make_client(handler) as client:
        with pytest.raises(ConnectorError, match="network error") as exc_info:
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert exc_info.value.attempts == 3
    assert calls["count"] == 3


def test_non_retryable_4xx_fails_immediately() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(400, content=b"bad request", request=request)

    with make_client(handler) as client:
        with pytest.raises(ConnectorError, match="HTTP 400") as exc_info:
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert exc_info.value.attempts == 1
    assert calls["count"] == 1


def test_invalid_json_and_malformed_pages_fail() -> None:
    with make_client(
        lambda request: httpx.Response(200, content=b"not json", request=request)
    ) as client:
        with pytest.raises(ConnectorError, match="invalid JSON"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    with make_client(lambda request: httpx.Response(200, json=[], request=request)) as client:
        with pytest.raises(ConnectorError, match="JSON object"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    with make_client(
        lambda request: httpx.Response(200, json={"items": "nope"}, request=request)
    ) as client:
        with pytest.raises(ConnectorError, match="items list"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    with make_client(
        lambda request: httpx.Response(200, json={"items": ["nope"]}, request=request)
    ) as client:
        with pytest.raises(ConnectorError, match="items must be objects"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    with make_client(
        lambda request: httpx.Response(200, json={"items": [], "next_cursor": 3}, request=request)
    ) as client:
        with pytest.raises(ConnectorError, match="next_cursor must be a string"):
            ToastConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_pagination_page_limit_guard() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"items": [toast_payload()], "next_cursor": "1"}, request=request
        )

    with make_client(handler) as client:
        with pytest.raises(ConnectorError, match="pagination exceeded 2 pages"):
            ToastConnector(client, "http://mock", make_settings(connector_max_pages=2)).fetch(
                date(2026, 3, 28)
            )


def test_retry_after_parsing_rejects_garbage_and_caps() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, json={"detail": "slow"}, headers={"Retry-After": "soon"}, request=request
        )

    with make_client(handler) as client:
        connector = ToastConnector(client, "http://mock", make_settings(connector_max_attempts=2))
        with pytest.raises(ConnectorError, match="HTTP 429 after 2 attempts"):
            connector.fetch(date(2026, 3, 28))


def test_opentable_include_future_sends_range_and_normalizes() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "items": [
                    reservation_payload(
                        id="today",
                        business_date="2026-03-29",
                        reservation_time="2026-03-29T19:00:00Z",
                    ),
                    reservation_payload(
                        id="future",
                        business_date="2026-04-05",
                        reservation_time="2026-04-05T19:00:00Z",
                    ),
                ],
                "next_cursor": None,
            },
            request=request,
        )

    with make_client(handler) as client:
        result = OpenTableConnector(client, "http://mock", make_settings()).fetch(
            date(2026, 3, 29), include_future=True
        )
    assert seen["date_from"] == "2026-03-29"
    assert seen["date_to"] == "2026-04-12"
    assert [record.external_id for record in result.records] == ["today", "future"]
    assert all(isinstance(record, NormalizedReservation) for record in result.records)


def test_opentable_exact_date_and_out_of_range_rejection() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.url.params))
        return httpx.Response(200, json={"items": [], "next_cursor": None}, request=request)

    with make_client(handler) as client:
        result = OpenTableConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert result.records == []
    assert seen["date_to"] == "2026-03-28"

    out_of_range = {
        "items": [
            reservation_payload(business_date="2026-03-29", reservation_time="2026-03-29T19:00:00Z")
        ],
        "next_cursor": None,
    }
    with make_client(
        lambda request: httpx.Response(200, json=out_of_range, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="outside requested range"):
            OpenTableConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_opentable_normalizer_validation_and_duplicates() -> None:
    connector = OpenTableConnector(
        make_client(lambda request: httpx.Response(500)), "http://mock", make_settings()
    )
    record = connector.normalize(reservation_payload())
    assert record.party_size == 4
    assert record.reserved_at.isoformat() == "2026-03-28T19:30:00+00:00"
    with pytest.raises(PayloadValidationError, match="does not match Europe/London date"):
        connector.normalize(reservation_payload(business_date="2026-03-27"))
    with pytest.raises(PayloadValidationError, match="unknown location"):
        connector.normalize(reservation_payload(location="leeds"))
    with pytest.raises(PayloadValidationError, match="invalid"):
        connector.normalize(reservation_payload(status="pending"))

    duplicate = {"items": [reservation_payload(), reservation_payload()], "next_cursor": None}
    with make_client(
        lambda request: httpx.Response(200, json=duplicate, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="duplicate reservation id"):
            OpenTableConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_google_ads_fetch_normalize_and_validation() -> None:
    payload = ads_payload()
    with make_client(lambda request: httpx.Response(500)) as client:
        connector = GoogleAdsConnector(client, "http://mock", make_settings())
        record = connector.normalize(payload)
    assert isinstance(record, NormalizedAdPerformance)
    assert record.spend == Decimal("100.00")
    assert record.attributed_revenue == Decimal("125.50")
    with pytest.raises(PayloadValidationError, match="unsupported currency"):
        connector.normalize(ads_payload(currency="EUR"))
    with pytest.raises(PayloadValidationError, match="unknown location"):
        connector.normalize(ads_payload(location="nowhere"))
    with pytest.raises(PayloadValidationError, match="invalid"):
        connector.normalize(ads_payload(spend="-1.00"))

    response = {"items": [ads_payload()], "next_cursor": None}
    with make_client(lambda request: httpx.Response(200, json=response, request=request)) as client:
        result = GoogleAdsConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))
    assert len(result.records) == 1

    duplicate = {"items": [ads_payload(), ads_payload()], "next_cursor": None}
    with make_client(
        lambda request: httpx.Response(200, json=duplicate, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="duplicate campaign id"):
            GoogleAdsConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))

    wrong_day = {"items": [ads_payload(business_date="2026-03-27")], "next_cursor": None}
    with make_client(
        lambda request: httpx.Response(200, json=wrong_day, request=request)
    ) as client:
        with pytest.raises(PayloadValidationError, match="does not match requested"):
            GoogleAdsConnector(client, "http://mock", make_settings()).fetch(date(2026, 3, 28))


def test_base_connector_is_abstract_and_retry_policy_floor() -> None:
    with pytest.raises(TypeError):
        BaseConnector(
            make_client(lambda request: httpx.Response(200)), "http://mock", make_settings()
        )  # type: ignore[abstract]
    settings = make_settings(connector_max_attempts=0)
    connector = ToastConnector(
        make_client(lambda request: httpx.Response(200)), "http://mock", settings
    )
    assert connector.retry_policy.max_attempts == 1
