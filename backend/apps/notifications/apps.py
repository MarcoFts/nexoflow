"""Configuración de la aplicación de notificaciones y aprobaciones humanas."""

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """Configuración del módulo de aprobaciones Human-in-the-Loop y notificaciones."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    verbose_name = "Notificaciones y Aprobaciones"
