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

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Claves de cifrado deterministas para entornos de prueba/CI sin .env
os.environ.setdefault("NEXOFLOW_ACTIVE_KEY_ID", "v1")
os.environ.setdefault(
    "NEXOFLOW_ENCRYPTION_KEYS_JSON",
    '{"v1":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="}',
)

# Caché en memoria local para que el throttling de pruebas sea determinista sin depender de Redis
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "nexoflow-test-cache",
    }
}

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
