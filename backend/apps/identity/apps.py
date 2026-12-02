"""Configuración de la aplicación Django identity."""

from django.apps import AppConfig


class IdentityConfig(AppConfig):
    """Configuración del módulo de identidad."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.identity"
    verbose_name = "NexoFlow Identity"
