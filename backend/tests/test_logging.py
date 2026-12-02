"""Pruebas del formateador JSON y filtro de redacción de secretos en logs."""

import json
import logging

from apps.core.logging import JsonLogFormatter, SensitiveDataFilter, redact_value


def test_redact_value_masks_sensitive_keys_and_bearer():
    """Debe ocultar claves sensibles en diccionarios y cabeceras Bearer."""
    data = {
        "user": "marco",
        "password": "super-secret-password",
        "nested": {"api_key": "12345", "ok": "visible"},
        "header": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig",
    }

    sanitized = redact_value(data)

    assert sanitized["user"] == "marco"
    assert sanitized["password"] == "[REDACTED]"
    assert sanitized["nested"]["api_key"] == "[REDACTED]"
    assert sanitized["nested"]["ok"] == "visible"
    assert sanitized["header"] == "Bearer [REDACTED]"


def test_json_log_formatter_outputs_valid_json_without_secrets():
    """Debe emitir JSON estructurado sin exponer tokens."""
    record = logging.LogRecord(
        name="nexoflow.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Intento con token=secret_abc_123",
        args=(),
        exc_info=None,
    )
    SensitiveDataFilter().filter(record)
    record.correlation_id = "corr-1"

    formatted = JsonLogFormatter().format(record)
    parsed = json.loads(formatted)

    assert parsed["level"] == "INFO"
    assert parsed["correlation_id"] == "corr-1"
    assert "secret_abc_123" not in parsed["message"]
    assert "[REDACTED]" in parsed["message"]
