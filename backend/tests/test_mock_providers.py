from __future__ import annotations

from fastapi.testclient import TestClient


def _dataset() -> dict:
    orders = [
        {
            "id": f"o-{i}",
            "location": "soho",
            "business_date": "2026-03-28",
            "placed_at": "2026-03-28T12:00:00Z",
            "service": "lunch",
            "covers": 2,
            "gross_sales": "50.00",
            "food_sales": "35.00",
            "beverage_sales": "15.00",
            "discounts": "0.00",
            "tax": "10.00",
            "tips": "2.00",
            "status": "completed",
            "currency": "GBP",
            "refunds": [],
        }
        for i in range(5)
    ]
    reservations = [
        {
            "id": f"r-{i}",
            "location": "mayfair",
            "business_date": day,
            "reservation_time": f"{day}T19:00:00Z",
            "service": "dinner",
            "party_size": 2,
            "status": "confirmed",
            "source": "website",
        }
        for i, day in enumerate(["2026-03-29", "2026-03-30", "2026-04-05"])
    ]
    campaigns = [
        {
            "campaign_id": "gads-soho-search",
            "campaign_name": "Soho Search",
            "location": "soho",
            "business_date": "2026-03-28",
            "impressions": 1000,
            "clicks": 50,
            "spend": "100.00",
            "attributed_revenue": "120.00",
            "currency": "GBP",
        }
    ]
    return {
        "toast": {"orders": orders},
        "opentable": {"reservations": reservations},
        "google_ads": {"campaigns": campaigns},
    }


def test_dataset_control_pagination_and_validation(mock_client: TestClient) -> None:
    health = mock_client.get("/health")
    assert health.status_code == 200
    assert health.json()["counts"] == {
        "orders": 0,
        "reservations": 0,
        "campaigns": 0,
        "expenses": 0,
    }

    loaded = mock_client.post("/control/dataset", json=_dataset())
    assert loaded.status_code == 200
    assert loaded.json()["counts"] == {
        "orders": 5,
        "reservations": 3,
        "campaigns": 1,
        "expenses": 0,
    }

    page_one = mock_client.get(
        "/providers/toast/orders",
        params={"business_date": "2026-03-28", "limit": 2},
    ).json()
    assert [item["id"] for item in page_one["items"]] == ["o-0", "o-1"]
    assert page_one["next_cursor"] == "2"
    assert page_one["total"] == 5
    assert page_one["items"][0]["food_sales"] == "35.00"
    assert page_one["items"][0]["beverage_sales"] == "15.00"

    page_two = mock_client.get(
        "/providers/toast/orders",
        params={"business_date": "2026-03-28", "limit": 2, "cursor": "2"},
    ).json()
    assert [item["id"] for item in page_two["items"]] == ["o-2", "o-3"]
    assert page_two["next_cursor"] == "4"

    last_page = mock_client.get(
        "/providers/toast/orders",
        params={"business_date": "2026-03-28", "limit": 2, "cursor": "4"},
    ).json()
    assert [item["id"] for item in last_page["items"]] == ["o-4"]
    assert last_page["next_cursor"] is None

    bad_cursor = mock_client.get(
        "/providers/toast/orders",
        params={"business_date": "2026-03-28", "cursor": "abc"},
    )
    assert bad_cursor.status_code == 400
    too_many = mock_client.get(
        "/providers/toast/orders",
        params={"business_date": "2026-03-28", "limit": 101},
    )
    assert too_many.status_code == 422

    reservations = mock_client.get(
        "/providers/opentable/reservations",
        params={"date_from": "2026-03-29", "date_to": "2026-03-30"},
    ).json()
    assert [item["id"] for item in reservations["items"]] == ["r-0", "r-1"]
    bad_range = mock_client.get(
        "/providers/opentable/reservations",
        params={"date_from": "2026-03-30", "date_to": "2026-03-29"},
    )
    assert bad_range.status_code == 400

    campaigns = mock_client.get(
        "/providers/google_ads/campaigns",
        params={"business_date": "2026-03-28"},
    ).json()
    assert [item["campaign_id"] for item in campaigns["items"]] == ["gads-soho-search"]


def test_dataset_control_rejects_invalid_payloads(mock_client: TestClient) -> None:
    bad = mock_client.post("/control/dataset", json={"toast": {"orders": "nope"}})
    assert bad.status_code == 422
    missing_date = mock_client.post("/control/dataset", json={"toast": {"orders": [{"id": "x"}]}})
    assert missing_date.status_code == 422
    bad_path = mock_client.post("/control/dataset", json={"toast": {"orders": [1]}})
    assert bad_path.status_code == 422


def test_faults_persistent_and_transient(mock_client: TestClient) -> None:
    assert mock_client.post("/control/dataset", json=_dataset()).status_code == 200

    bad_provider = mock_client.post(
        "/control/faults", json={"provider": "stripe", "status_code": 500}
    )
    assert bad_provider.status_code == 422
    bad_status = mock_client.post("/control/faults", json={"provider": "toast", "status_code": 418})
    assert bad_status.status_code == 422
    bad_times = mock_client.post(
        "/control/faults", json={"provider": "toast", "status_code": 500, "times": 0}
    )
    assert bad_times.status_code == 422

    set_fault = mock_client.post("/control/faults", json={"provider": "toast", "status_code": 500})
    assert set_fault.status_code == 200
    assert set_fault.json()["faults"]["toast"]["status_code"] == 500
    assert mock_client.get("/control/faults").json()["faults"]["toast"]["remaining"] is None
    assert (
        mock_client.get(
            "/providers/toast/orders", params={"business_date": "2026-03-28"}
        ).status_code
        == 500
    )
    assert (
        mock_client.get(
            "/providers/toast/orders", params={"business_date": "2026-03-28"}
        ).status_code
        == 500
    )

    clear = mock_client.delete("/control/faults")
    assert clear.status_code == 200
    assert clear.json() == {"faults": {}}
    assert (
        mock_client.get(
            "/providers/toast/orders", params={"business_date": "2026-03-28"}
        ).status_code
        == 200
    )

    transient = mock_client.post(
        "/control/faults",
        json={"provider": "opentable", "status_code": 429, "times": 1},
    )
    assert transient.status_code == 200
    first = mock_client.get("/providers/opentable/reservations", params={"date_from": "2026-03-29"})
    assert first.status_code == 429
    assert first.headers["Retry-After"] == "0"
    second = mock_client.get(
        "/providers/opentable/reservations", params={"date_from": "2026-03-29"}
    )
    assert second.status_code == 200
    assert mock_client.get("/control/faults").json()["faults"] == {}


def test_loading_dataset_clears_faults(mock_client: TestClient) -> None:
    mock_client.post("/control/faults", json={"provider": "google_ads", "status_code": 500})
    assert mock_client.get("/control/faults").json()["faults"]
    assert mock_client.post("/control/dataset", json=_dataset()).status_code == 200
    assert mock_client.get("/control/faults").json()["faults"] == {}
