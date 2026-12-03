# NexoFlow — Intelligent Business Automation Platform

**Connect. Automate. Evolve.**

Plataforma SaaS comercial, modular, segura y escalable para la automatización inteligente de procesos empresariales.

## Stack Tecnológico

- **Backend:** Python 3.12 · Django 5.2 LTS · Django REST Framework 3.18.3 · Celery 5.7.0 · Redis 7 · PostgreSQL 16.
- **Frontend:** React 19 · TypeScript estricto · Vite · Tailwind CSS v4 · TanStack Query · React Router.
- **Infraestructura:** Docker · Docker Compose (perfiles separados para desarrollo, producción y pruebas) · GitHub Actions.

## Inicio Rápido con Docker

```bash
# 1. Copiar plantilla de variables de entorno
cp .env.example .env

# 2. Construir y levantar los 5 servicios base (db, redis, backend, celery_worker, frontend)
docker compose up -d --build

# 3. Verificar estado de los contenedores
docker compose ps
```

- **Frontend:** `http://localhost:5173`
- **Healthcheck API:** `http://localhost:8000/api/v1/health/`
- **Documentación OpenAPI (solo desarrollo):** `http://localhost:8000/api/v1/docs/`

Consulta [la guía de Docker](docs/development/docker.md) para el detalle completo de comandos y sus efectos.

## Documentación

- [Visión general de arquitectura](docs/architecture/overview.md)
- [Guía de Docker y operaciones](docs/development/docker.md)
- [Configuración de desarrollo local](docs/development/local-setup.md)
- [Decisiones arquitectónicas (ADRs)](docs/decisions/ADR-001-arquitectura-monolito-modular.md)
- [Política de seguridad](SECURITY.md)
- [Guía de contribución](CONTRIBUTING.md)
