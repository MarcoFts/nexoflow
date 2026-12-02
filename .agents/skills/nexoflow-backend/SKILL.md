---
name: nexoflow-backend
description: >-
  Estándares de desarrollo backend para NexoFlow con Python 3.12, Django 5.2 LTS,
  Django REST Framework 3.18.3, drf-spectacular y Celery 5.7.0. Usar al crear o
  modificar modelos, serializers, vistas, servicios, tareas o settings en backend/.
---

# Estándares Backend de NexoFlow

## Stack fijado
- Python `3.12`, Django `5.2.20`, DRF `3.18.3`, `drf-spectacular==0.30.0`, Celery `5.7.0`, Redis `8.2.0`, `psycopg[binary]==3.3.9`.
- Todas las versiones en `backend/pyproject.toml` deben estar fijadas con `==`.

## Convenciones de código
- Docstrings y comentarios en **español**; identificadores en inglés.
- Versionado de API obligatorio bajo `/api/v1/`.
- Separar lógica de negocio en `services.py` y consultas complejas en `selectors.py`; mantener `views.py` y `serializers.py` delgados.
- Prevenir consultas N+1 usando `select_related` y `prefetch_related`.
- Documentar endpoints con `@extend_schema` de `drf-spectacular`.

## Celery y tareas asíncronas
- Pasar siempre IDs primitivos (`str(uuid)`) a las tareas, nunca objetos ORM ni secretos.
- Garantizar idempotencia en tareas con `acks_late=True`.
- Toda tarea que consulte datos multi-tenant debe abrir `tenant_transaction(organization_id)`.

## Verificación antes de entregar
- `ruff check .` y `ruff format --check .`
- `bandit -r apps config -q`
- `python manage.py makemigrations --check --dry-run`
- `pytest`
