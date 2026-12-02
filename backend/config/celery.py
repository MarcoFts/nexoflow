"""Configuración de Celery para la ejecución asíncrona de tareas en NexoFlow."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("nexoflow")
app.config_from_object("django.conf:settings", namespace="CELERY")

# Descubrimiento automático de tareas en todas las apps instaladas
app.autodiscover_tasks()
