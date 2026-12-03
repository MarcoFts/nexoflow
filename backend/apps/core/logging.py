"""Utilidades de logging estructurado en JSON y redacción de datos sensibles."""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from apps.core.middleware import get_correlation_id
from apps.core.observability import get_span_id, get_trace_id

# Patrones de claves o fragmentos que nunca deben quedar expuestos en logs
SENSITIVE_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "api_key",
        "apikey",
        "cookie",
        "set-cookie",
        "csrftoken",
        "private_key",
        "encryption_key",
    }
)

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"((?:password|secret|token|api_key|authorization)\s*[=:]\s*)([^\s,;]+)",
    re.IGNORECASE,
)


def redact_value(value: Any, key: str | None = None) -> Any:
    """Redacta recursivamente valores asociados a claves sensibles."""
    if key and key.lower() in SENSITIVE_KEYS:
        return "[REDACTED]"

    if isinstance(value, dict):
        return {k: redact_value(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(item) for item in value)
    if isinstance(value, str):
        masked = _BEARER_RE.sub(r"\1[REDACTED]", value)
        masked = _KV_SECRET_RE.sub(r"\1[REDACTED]", masked)
        return masked
    return value


class CorrelationIdFilter(logging.Filter):
    """Inyecta correlation_id, trace_id y span_id en cada registro de log."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id() or "-"
        record.trace_id = get_trace_id() or "-"
        record.span_id = get_span_id() or "-"
        return True


class SensitiveDataFilter(logging.Filter):
    """Redacta secretos en el mensaje y argumentos del registro antes de formatearlo."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_value(record.msg)
        if isinstance(record.args, dict):
            record.args = redact_value(record.args)
        elif isinstance(record.args, tuple):
            record.args = tuple(redact_value(arg) for arg in record.args)
        return True


class JsonLogFormatter(logging.Formatter):
    """Formateador de logs en JSON estructurado compatible con observabilidad."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", "-"),
            "trace_id": getattr(record, "trace_id", "-"),
            "message": redact_value(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)
