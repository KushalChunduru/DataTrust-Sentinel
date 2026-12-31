"""Structured JSON logging with correlation IDs and sensitive data redaction."""

import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone

from app.config import settings

correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)
user_id_var: ContextVar[str | None] = ContextVar("user_id", default=None)

SENSITIVE_KEY = re.compile(r"password|token|secret|api_?key|authorization", re.IGNORECASE)
# Matches key=value, "key": "value" and "Authorization: Bearer value" inside free text.
SENSITIVE_TEXT = re.compile(
    r"((?:password|passwd|token|secret|api_?key|authorization)[\w]*[\"']?\s*[=:]\s*(?:bearer\s+)?[\"']?)"
    r"([^\s\"'&,}]+)",
    re.IGNORECASE,
)
REDACTED = "***REDACTED***"

_STANDARD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "taskName", "color_message"}


def redact_text(text: str) -> str:
    return SENSITIVE_TEXT.sub(lambda m: m.group(1) + REDACTED, text)


def redact(obj):
    if isinstance(obj, dict):
        return {k: REDACTED if SENSITIVE_KEY.search(str(k)) else redact(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(i) for i in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
            "correlation_id": correlation_id_var.get(),
            "user_id": user_id_var.get(),
            "duration_ms": None,
        }
        extra = redact({k: v for k, v in record.__dict__.items() if k not in _STANDARD_ATTRS})
        for key in ("correlation_id", "user_id", "duration_ms"):
            if key in extra:
                entry[key] = extra.pop(key)
        if extra:
            entry["extra"] = extra
        if record.exc_info:
            entry["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))

    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Requests are logged by SecurityHeadersMiddleware; uvicorn's access log would repeat them with query strings.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
