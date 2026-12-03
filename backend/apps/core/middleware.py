"""Middleware transversal para trazabilidad de peticiones en NexoFlow."""

import uuid
from collections.abc import Callable
from contextvars import ContextVar

from django.http import HttpRequest, HttpResponse

from apps.core.observability import format_traceparent, trace_context

# Variable de contexto segura por hilo/corutina para propagar el correlation_id a los logs
_correlation_id_ctx: ContextVar[str | None] = ContextVar("correlation_id", default=None)


def get_correlation_id() -> str | None:
    """Devuelve el identificador de correlación activo en la petición actual."""
    return _correlation_id_ctx.get()


class CorrelationIdMiddleware:
    """Asigna y propaga un identificador X-Correlation-ID en cada petición HTTP."""

    HEADER_NAME = "X-Correlation-ID"

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming_id = request.headers.get(self.HEADER_NAME, "").strip()
        correlation_id = incoming_id[:64] if incoming_id else str(uuid.uuid4())
        request.correlation_id = correlation_id  # type: ignore[attr-defined]

        token = _correlation_id_ctx.set(correlation_id)
        try:
            with trace_context(request.headers.get("traceparent")) as (trace_id, span_id):
                request.trace_id = trace_id  # type: ignore[attr-defined]
                request.span_id = span_id  # type: ignore[attr-defined]
                request.traceparent = (  # type: ignore[attr-defined]
                    format_traceparent(trace_id, span_id) if trace_id and span_id else None
                )
                response = self.get_response(request)
                if trace_id and span_id:
                    response["traceparent"] = format_traceparent(trace_id, span_id)
                    response["X-Trace-ID"] = trace_id
        finally:
            _correlation_id_ctx.reset(token)

        response[self.HEADER_NAME] = correlation_id
        return response


class SecurityHeadersMiddleware:
    """Inyecta cabeceras defensivas OWASP ASVS y Cache-Control no-store en API sensible."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")

        if request.path.startswith("/api/v1/auth/") or request.path.startswith(
            "/api/v1/organizations/"
        ):
            response["Cache-Control"] = "no-store"
        return response
