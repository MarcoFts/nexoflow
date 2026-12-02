# Imagen base reproducible con Python 3.12 para NexoFlow Backend
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencias mínimas del sistema para psycopg y healthchecks HTTP
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
  && rm -rf /var/lib/apt/lists/*

# Usuario no privilegiado para ejecutar todos los procesos del contenedor
RUN groupadd --gid 1000 appuser \
  && useradd --uid 1000 --gid 1000 --create-home --shell /bin/sh appuser

COPY backend/pyproject.toml /app/pyproject.toml
COPY infrastructure/scripts/backend-entrypoint.sh /usr/local/bin/backend-entrypoint.sh
RUN chmod +x /usr/local/bin/backend-entrypoint.sh

# Etapa de desarrollo (incluye linters, bandit y pytest)
FROM base AS dev

RUN pip install --upgrade pip \
  && pip install -e ".[dev]"

COPY backend /app
RUN chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/backend-entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# Etapa de producción (sin herramientas de desarrollo ni compiladores)
FROM base AS prod

RUN pip install --upgrade pip \
  && pip install .

COPY backend /app
RUN chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/backend-entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
