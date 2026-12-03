"""Vistas del módulo transversal core de NexoFlow."""

import hmac
import logging

import redis
from django.conf import settings
from django.db import connection
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.crypto import EnvKeyProvider
from apps.core.metrics import render_prometheus_metrics
from apps.core.observability import is_otel_enabled

logger = logging.getLogger("nexoflow.health")


def _check_database() -> str:
    """Verifica conectividad básica contra PostgreSQL."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            cursor.fetchone()
        return "ok"
    except Exception:
        logger.exception("Fallo en verificación de salud de PostgreSQL.")
        return "error"


def _check_redis() -> str:
    """Verifica conectividad básica contra Redis mediante PING."""
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
        )
        try:
            return "ok" if client.ping() else "error"
        finally:
            client.close()
    except Exception:
        logger.exception("Fallo en verificación de salud de Redis.")
        return "error"


class HealthCheckView(APIView):
    """Endpoint público de estado para monitoreo, Docker healthchecks y frontend."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Estado de salud del sistema",
        description=(
            "Comprueba conectividad real con PostgreSQL y Redis sin exponer detalles internos."
        ),
        responses={
            200: OpenApiResponse(description="Todos los servicios críticos están operativos."),
            503: OpenApiResponse(description="Alguno de los servicios críticos está degradado."),
        },
        tags=["System"],
    )
    def get(self, request: Request) -> Response:
        """Devuelve el estado agregado del backend, base de datos y Redis."""
        db_status = _check_database()
        redis_status = _check_redis()
        healthy = db_status == "ok" and redis_status == "ok"

        payload = {
            "status": "ok" if healthy else "degraded",
            "version": settings.NEXOFLOW_VERSION,
            "checks": {
                "database": db_status,
                "redis": redis_status,
            },
            "observability": {
                "otel_enabled": is_otel_enabled(),
                "metrics_endpoint": "/api/v1/metrics/",
            },
        }
        http_status = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(payload, status=http_status)


class LivenessCheckView(APIView):
    """Sonda liviana de liveness para orquestadores de contenedores."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Sonda de liveness", tags=["System"])
    def get(self, request: Request) -> Response:
        """Confirma que el proceso Django responde peticiones HTTP."""
        return Response(
            {"status": "alive", "version": settings.NEXOFLOW_VERSION},
            status=status.HTTP_200_OK,
        )


class ReadinessCheckView(APIView):
    """Sonda de readiness: valida DB, Redis y anillo de claves AES-256-GCM."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(summary="Sonda de readiness", tags=["System"])
    def get(self, request: Request) -> Response:
        """Verifica que todas las dependencias críticas estén listas para tráfico."""
        db_status = _check_database()
        redis_status = _check_redis()
        try:
            EnvKeyProvider.from_env()
            encryption_status = "ok"
        except Exception:
            logger.exception("Fallo al validar anillo de claves AES-256-GCM en readiness.")
            encryption_status = "error"

        ready = db_status == "ok" and redis_status == "ok" and encryption_status == "ok"
        payload = {
            "status": "ready" if ready else "not_ready",
            "version": settings.NEXOFLOW_VERSION,
            "checks": {
                "database": db_status,
                "redis": redis_status,
                "encryption": encryption_status,
            },
        }
        return Response(
            payload,
            status=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class MetricsView(APIView):
    """Expone métricas Prometheus 0.0.4 protegidas por token, Platform Admin o red local."""

    permission_classes = [AllowAny]

    def _is_authorized(self, request: Request) -> bool:
        user = getattr(request, "user", None)
        if user and user.is_authenticated and getattr(user, "is_platform_admin", False):
            return True

        configured_token = getattr(settings, "NEXOFLOW_METRICS_TOKEN", "")
        if configured_token:
            auth_hdr = str(request.headers.get("Authorization", ""))
            bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
            header_tok = str(request.headers.get("X-Metrics-Token", "")).strip()
            candidate = bearer or header_tok
            return bool(candidate and hmac.compare_digest(candidate, configured_token))

        if settings.DEBUG:
            remote_addr = str(request.META.get("REMOTE_ADDR", "")).strip()
            host = request.get_host().split(":", 1)[0].lower()
            return remote_addr in {"127.0.0.1", "::1"} or host in {"localhost", "testserver"}

        return False

    @extend_schema(summary="Métricas Prometheus", tags=["System"])
    def get(self, request: Request) -> HttpResponse:
        if not self._is_authorized(request):
            return HttpResponse(
                "Acceso denegado a métricas.",
                status=status.HTTP_403_FORBIDDEN,
                content_type="text/plain; charset=utf-8",
            )
        return HttpResponse(
            render_prometheus_metrics(),
            status=status.HTTP_200_OK,
            content_type="text/plain; version=0.0.4; charset=utf-8",
        )
