"""Publicación y formato de eventos Server-Sent Events (SSE) vía Redis Pub/Sub."""

import contextlib
import json
import logging
from typing import Any

import redis
from django.conf import settings

from apps.core.logging import redact_value
from apps.execution.models import ExecutionStatus

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = frozenset(
    {
        ExecutionStatus.COMPLETED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
        ExecutionStatus.WAITING_APPROVAL,
    }
)


def execution_channel_name(organization_id: str, execution_id: str) -> str:
    """Construye el canal Redis Pub/Sub aislado por organización y ejecución."""
    return f"nexoflow:org:{organization_id}:exec:{execution_id}"


def get_execution_redis_client() -> redis.Redis:
    """Crea un cliente Redis de corta latencia para Pub/Sub de ejecuciones."""
    return redis.Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=1.5,
        socket_timeout=1.5,
        decode_responses=True,
    )


def format_sse_event(event_type: str, data: dict[str, Any]) -> str:
    """Serializa un evento en formato estándar Server-Sent Events."""
    return f"event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n"


def publish_execution_event(
    *,
    organization_id: str,
    execution_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    """Publica un evento redactado en Redis Pub/Sub sin interrumpir el motor ante fallos."""
    channel = execution_channel_name(organization_id, execution_id)
    message = json.dumps(
        {"event": event_type, "data": redact_value(payload)},
        default=str,
    )
    client: redis.Redis | None = None
    try:
        client = get_execution_redis_client()
        client.publish(channel, message)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo publicar evento SSE en Redis (%s): %s", channel, exc)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()
