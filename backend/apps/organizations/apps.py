"""Configuración de la aplicación Django organizations."""

from django.apps import AppConfig


class OrganizationsConfig(AppConfig):
    """Configuración del módulo de organizaciones y RBAC."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.organizations"
    verbose_name = "NexoFlow Organizations"
