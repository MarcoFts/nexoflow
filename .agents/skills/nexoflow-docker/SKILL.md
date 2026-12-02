---
name: nexoflow-docker
description: >-
  Guía operativa y de seguridad para Docker, Dockerfiles multi-stage y Docker Compose
  en NexoFlow (desarrollo, producción y pruebas). Usar al modificar Dockerfiles,
  docker-compose*.yml, entrypoints o flujos de contenedores.
---

# Estándares Docker de NexoFlow

## Separación estricta de entornos
- `docker-compose.yml`: exclusivo para **desarrollo** (targets `dev`, hot-reload, `.env`).
- `docker-compose.prod.yml`: exclusivo para **producción** (targets `prod`, Gunicorn + Nginx no-root, sin bind mounts de código, límites de recursos, variables obligatorias sin defaults inseguros).
- `docker-compose.test.yml`: exclusivo para **pruebas aisladas** sin afectar volúmenes persistentes.

## Servicios iniciales
- Arranque base con 5 servicios: `db`, `redis`, `backend`, `celery_worker`, `frontend`.
- **No** levantar `celery_beat` hasta que existan tareas programadas reales en el proyecto.

## Reglas de seguridad e imagen
- Usar usuarios no privilegiados (`appuser`, `node`, `nginx-unprivileged`).
- Usar `init: true` para manejo correcto de señales (`SIGTERM`).
- Mantener `db` y `redis` únicamente en la red interna `backend_net` sin exponer puertos al host por defecto.
- Scripts `.sh` deben guardarse siempre con finales de línea **LF** (`\n`).
- Prohibido ejecutar `docker compose down -v` sin autorización explícita del usuario.
