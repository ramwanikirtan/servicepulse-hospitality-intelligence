from __future__ import annotations


class ConnectorError(Exception):
    """A provider could not be fetched or failed response validation."""

    def __init__(self, message: str, *, attempts: int = 0) -> None:
        super().__init__(message)
        self.attempts = attempts


class PayloadValidationError(ConnectorError):
    """Provider payload failed schema, currency, date or identifier validation."""
