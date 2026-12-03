"""Tareas asíncronas base del módulo core."""

from celery import shared_task


@shared_task(name="core.health_ping")
def health_ping_task() -> str:
    """Tarea mínima de verificación para comprobar que el worker de Celery responde."""
    return "pong"
