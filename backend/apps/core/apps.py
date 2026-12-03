"""Configuración de la aplicación Django core."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Configuración del módulo transversal core."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "NexoFlow Core"
