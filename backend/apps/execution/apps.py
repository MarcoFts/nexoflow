"""Configuración de la aplicación Django execution."""

from django.apps import AppConfig


class ExecutionConfig(AppConfig):
    """Configuración del módulo Execution Engine."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.execution"
    verbose_name = "NexoFlow Execution Engine"
