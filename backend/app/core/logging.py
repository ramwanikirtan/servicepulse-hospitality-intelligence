"""One JSON object per log line, so logs can be searched by run ID or provider."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime

# Attributes every LogRecord has; anything else was passed through ``extra``.
STANDARD_FIELDS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
URL_PASSWORD = re.compile(r"(://[^:/@\s]+:)[^@\s]+(@)")


def redact(text: str) -> str:
    """Hide the password in URLs such as postgresql://user:password@host."""
    return URL_PASSWORD.sub(r"\1***\2", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        entry |= {
            key: value for key, value in vars(record).items() if key not in STANDARD_FIELDS
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return redact(json.dumps(entry, default=str))


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    # basicConfig does nothing if the host (for example pytest) already set up logging.
    logging.basicConfig(level=level.upper(), handlers=[handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
