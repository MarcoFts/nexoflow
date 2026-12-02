"""Vistas del módulo transversal core de NexoFlow."""

import logging

import redis
from django.conf import settings
from django.db import connection
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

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
        }
        http_status = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(payload, status=http_status)
