"""Configuración aislada para ejecución de pruebas automatizadas con Pytest."""

import os

from .base import *  # noqa: F403

DEBUG = False

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-production")

# Hashing rápido exclusivamente para acelerar la suite de pruebas
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

# Ejecución síncrona de tareas en pruebas unitarias
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Permitir ejecutar pruebas en PostgreSQL dentro de Docker/CI
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "nexoflow"),
        "USER": os.environ.get("POSTGRES_USER", "nexoflow"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "nexoflow_dev_password"),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}
