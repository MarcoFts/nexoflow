"""Configuración de la aplicación de facturación, planes y cuotas SaaS."""

from django.apps import AppConfig


class BillingConfig(AppConfig):
    """Configuración del módulo Billing."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.billing"
    verbose_name = "Facturación y Planes"
