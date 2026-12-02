"""Configuración de la aplicación Django analytics."""

from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    """Configuración del módulo de analítica y métricas."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analytics"
    verbose_name = "NexoFlow Analytics"
