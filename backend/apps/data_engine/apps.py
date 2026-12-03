"""Configuración de la aplicación de procesamiento y calidad de datos de NexoFlow."""

from django.apps import AppConfig


class DataEngineConfig(AppConfig):
    """Configuración del módulo declarativo Data Engine."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.data_engine"
    verbose_name = "Motor de Datos"
