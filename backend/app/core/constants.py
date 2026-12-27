LOCATIONS: tuple[dict[str, object], ...] = (
    {"slug": "mayfair", "name": "Mayfair", "capacity": 120, "timezone": "Europe/London"},
    {"slug": "soho", "name": "Soho", "capacity": 85, "timezone": "Europe/London"},
    {"slug": "chelsea", "name": "Chelsea", "capacity": 65, "timezone": "Europe/London"},
)

LOCATION_BY_SLUG: dict[str, dict[str, object]] = {str(item["slug"]): item for item in LOCATIONS}
LOCATION_TIMEZONES: dict[str, str] = {
    str(item["slug"]): str(item["timezone"]) for item in LOCATIONS
}
LOCATION_CAPACITY: dict[str, int] = {str(item["slug"]): int(item["capacity"]) for item in LOCATIONS}

PROVIDER_LABELS: dict[str, str] = {
    "toast": "Toast",
    "opentable": "OpenTable",
    "google_ads": "Google Ads",
    "resy": "Resy",
    "meta_ads": "Meta Ads",
    "quickbooks": "QuickBooks",
}

AD_PROVIDERS: tuple[str, ...] = ("google_ads", "meta_ads")
RESERVATION_SERVICES: tuple[str, ...] = ("lunch", "dinner")
RESERVATION_FUTURE_DAYS = 14
SUPPORTED_CURRENCY = "GBP"
