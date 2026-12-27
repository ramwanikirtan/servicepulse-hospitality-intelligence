from __future__ import annotations

import threading
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# Each provider serves one collection; the second value is its ID field.
DATASETS = {
    "toast": ("orders", "id"),
    "opentable": ("reservations", "id"),
    "google_ads": ("campaigns", "campaign_id"),
    "resy": ("reservations", "id"),
    "meta_ads": ("campaigns", "campaign_id"),
    "quickbooks": ("expenses", "id"),
}
PROVIDERS = tuple(DATASETS)


class FaultRequest(BaseModel):
    provider: str
    status_code: int = 500
    times: int | None = Field(default=None, ge=1)


class MockStore:
    """In-memory provider data. The seed script owns what lives here."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._faults: dict[str, dict[str, Any]] = {}

    def load_dataset(self, dataset: dict[str, Any]) -> dict[str, int]:
        if not isinstance(dataset, dict):
            raise ValueError("Dataset must be a JSON object")

        data: dict[str, dict[str, list[dict[str, Any]]]] = {}
        for provider, (collection, id_key) in DATASETS.items():
            name = f"{provider}.{collection}"
            items = _require_list((dataset.get(provider) or {}).get(collection, []), name)
            data[provider] = _index_by_date(items, name, id_key)

        with self._lock:
            self._data = data
            self._faults = {}
        return self.counts()

    def rows_for(self, provider: str, business_date: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._data.get(provider, {}).get(business_date, []))

    def rows_between(self, provider: str, date_from: str, date_to: str) -> list[dict[str, Any]]:
        with self._lock:
            by_date = self._data.get(provider, {})
            return [
                row for day in sorted(by_date) if date_from <= day <= date_to for row in by_date[day]
            ]

    def set_fault(self, provider: str, status_code: int, times: int | None) -> None:
        with self._lock:
            self._faults[provider] = {"status_code": status_code, "remaining": times}

    def clear_faults(self) -> None:
        with self._lock:
            self._faults = {}

    def faults(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self._faults.items()}

    def consume_fault(self, provider: str) -> int | None:
        with self._lock:
            fault = self._faults.get(provider)
            if fault is None:
                return None
            remaining = fault["remaining"]
            if remaining is not None:
                remaining -= 1
                if remaining <= 0:
                    del self._faults[provider]
                else:
                    fault["remaining"] = remaining
            return int(fault["status_code"])

    def counts(self) -> dict[str, int]:
        """Records per collection, summed over the providers that share it."""
        with self._lock:
            totals = {collection: 0 for collection, _ in DATASETS.values()}
            for provider, by_date in self._data.items():
                totals[DATASETS[provider][0]] += sum(len(rows) for rows in by_date.values())
            return totals


def _require_list(value: Any, name: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(f"{name}[{index}] must be an object")
        if not isinstance(item.get("business_date"), str):
            raise ValueError(f"{name}[{index}].business_date is required")
    return value


def _index_by_date(
    items: list[dict[str, Any]], name: str, id_key: str
) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if not item.get(id_key):
            raise ValueError(f"{name} item is missing {id_key}")
        index.setdefault(item["business_date"], []).append(item)
    for bucket in index.values():
        bucket.sort(key=lambda row: str(row[id_key]))
    return index


store = MockStore()
app = FastAPI(title="ServicePulse Mock Providers", version="0.1.0")


def _fault_response(provider: str) -> JSONResponse | None:
    status_code = store.consume_fault(provider)
    if status_code is None:
        return None
    headers = {"Retry-After": "0"} if status_code == 429 else None
    return JSONResponse(
        status_code=status_code,
        content={"detail": f"Simulated {status_code} for {provider}", "provider": provider},
        headers=headers,
    )


def _paginate(
    items: list[dict[str, Any]], limit: int, cursor: str | None
) -> dict[str, Any]:
    offset = 0
    if cursor is not None:
        try:
            offset = int(cursor)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid cursor") from exc
        if offset < 0:
            raise HTTPException(status_code=400, detail="Invalid cursor")
    page = items[offset : offset + limit]
    next_offset = offset + limit
    return {
        "items": page,
        "next_cursor": str(next_offset) if next_offset < len(items) else None,
        "total": len(items),
    }


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "providers": list(PROVIDERS), "counts": store.counts()}


@app.post("/control/dataset")
def load_dataset(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        counts = store.load_dataset(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"status": "ok", "counts": counts}


@app.post("/control/faults")
def set_fault(request: FaultRequest) -> dict[str, Any]:
    if request.provider not in PROVIDERS:
        raise HTTPException(
            status_code=422,
            detail=f"provider must be one of {', '.join(PROVIDERS)}",
        )
    if request.status_code not in (429, 500):
        raise HTTPException(status_code=422, detail="status_code must be 429 or 500")
    store.set_fault(request.provider, request.status_code, request.times)
    return {"faults": store.faults()}


@app.get("/control/faults")
def get_faults() -> dict[str, Any]:
    return {"faults": store.faults()}


@app.delete("/control/faults")
def clear_faults() -> dict[str, Any]:
    store.clear_faults()
    return {"faults": {}}


def _daily_page(provider: str, business_date: str, limit: int, cursor: str | None) -> Any:
    fault = _fault_response(provider)
    if fault is not None:
        return fault
    return _paginate(store.rows_for(provider, business_date), limit, cursor)


def _range_page(
    provider: str, date_from: str, date_to: str | None, limit: int, cursor: str | None
) -> Any:
    fault = _fault_response(provider)
    if fault is not None:
        return fault
    end = date_to or date_from
    if end < date_from:
        raise HTTPException(status_code=400, detail="date_to must be on or after date_from")
    return _paginate(store.rows_between(provider, date_from, end), limit, cursor)


@app.get("/providers/toast/orders")
def toast_orders(
    business_date: str = Query(...),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _daily_page("toast", business_date, limit, cursor)


@app.get("/providers/opentable/reservations")
def opentable_reservations(
    date_from: str = Query(...),
    date_to: str | None = Query(None),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _range_page("opentable", date_from, date_to, limit, cursor)


@app.get("/providers/resy/reservations")
def resy_reservations(
    date_from: str = Query(...),
    date_to: str | None = Query(None),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _range_page("resy", date_from, date_to, limit, cursor)


@app.get("/providers/google_ads/campaigns")
def google_ads_campaigns(
    business_date: str = Query(...),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _daily_page("google_ads", business_date, limit, cursor)


@app.get("/providers/meta_ads/campaigns")
def meta_ads_campaigns(
    business_date: str = Query(...),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _daily_page("meta_ads", business_date, limit, cursor)


@app.get("/providers/quickbooks/expenses")
def quickbooks_expenses(
    business_date: str = Query(...),
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = Query(None),
) -> Any:
    return _daily_page("quickbooks", business_date, limit, cursor)
