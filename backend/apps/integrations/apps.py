"""Configuración de la aplicación de integraciones de NexoFlow."""

from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    """Configuración del módulo de integraciones, webhooks y conectores."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrations"
    verbose_name = "Integraciones"
