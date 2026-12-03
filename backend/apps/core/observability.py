"""Utilidades de trazabilidad distribuida W3C Trace Context (OpenTelemetry-compatible)."""

import contextlib
import re
import secrets
from contextvars import ContextVar

from django.conf import settings

_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")

_trace_id_ctx: ContextVar[str | None] = ContextVar("trace_id", default=None)
_span_id_ctx: ContextVar[str | None] = ContextVar("span_id", default=None)


def is_otel_enabled() -> bool:
    """Indica si la propagación W3C traceparent está habilitada."""
    return bool(getattr(settings, "OTEL_ENABLED", True))


def generate_trace_id() -> str:
    """Genera un trace_id W3C de 128 bits (32 hex chars)."""
    return secrets.token_hex(16)


def generate_span_id() -> str:
    """Genera un span_id W3C de 64 bits (16 hex chars)."""
    return secrets.token_hex(8)


def parse_traceparent(header_value: str | None) -> tuple[str, str, str] | None:
    """Valida y extrae (trace_id, parent_span_id, flags) de una cabecera traceparent."""
    if not header_value:
        return None
    cleaned = header_value.strip().lower()
    match = _TRACEPARENT_RE.match(cleaned)
    if not match:
        return None
    trace_id, span_id, flags = match.groups()
    if trace_id == "0" * 32 or span_id == "0" * 16:
        return None
    return trace_id, span_id, flags


def format_traceparent(trace_id: str, span_id: str, flags: str = "01") -> str:
    """Formatea una cabecera W3C traceparent estándar."""
    return f"00-{trace_id}-{span_id}-{flags}"


def get_trace_id() -> str | None:
    """Devuelve el trace_id activo en el contexto actual."""
    return _trace_id_ctx.get()


def get_span_id() -> str | None:
    """Devuelve el span_id activo en el contexto actual."""
    return _span_id_ctx.get()


def get_traceparent() -> str | None:
    """Devuelve la cabecera W3C traceparent activa si hay traza en curso."""
    trace_id = _trace_id_ctx.get()
    span_id = _span_id_ctx.get()
    if not trace_id or not span_id:
        return None
    return format_traceparent(trace_id, span_id)


@contextlib.contextmanager
def trace_context(incoming_traceparent: str | None = None):
    """Abre un span hijo propagando el trace_id entrante o iniciando una traza nueva."""
    if not is_otel_enabled():
        yield None, None
        return

    parsed = parse_traceparent(incoming_traceparent)
    trace_id = parsed[0] if parsed else (_trace_id_ctx.get() or generate_trace_id())
    span_id = generate_span_id()

    t_tok = _trace_id_ctx.set(trace_id)
    s_tok = _span_id_ctx.set(span_id)
    try:
        yield trace_id, span_id
    finally:
        _span_id_ctx.reset(s_tok)
        _trace_id_ctx.reset(t_tok)
