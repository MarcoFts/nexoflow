"""Configuración de la aplicación Django workflows."""

from django.apps import AppConfig


class WorkflowsConfig(AppConfig):
    """Configuración del módulo de workflows y Flow Builder."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.workflows"
    verbose_name = "NexoFlow Workflows"
