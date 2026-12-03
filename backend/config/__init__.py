"""Inicialización del paquete de configuración de NexoFlow."""

from .celery import app as celery_app

__all__ = ("celery_app",)
