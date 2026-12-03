"""Configuración de la aplicación de inteligencia artificial de NexoFlow."""

from django.apps import AppConfig


class IntelligenceConfig(AppConfig):
    """Configuración del módulo agnóstico de IA, prompts y control de costos."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.intelligence"
    verbose_name = "Inteligencia Artificial"
