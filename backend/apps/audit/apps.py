"""Configuración de la aplicación Django audit."""

from django.apps import AppConfig


class AuditConfig(AppConfig):
    """Configuración del módulo de auditoría."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.audit"
    verbose_name = "NexoFlow Audit"
