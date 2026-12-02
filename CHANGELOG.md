# Registro de Cambios (CHANGELOG)

Todos los cambios relevantes de NexoFlow se documentan en este archivo siguiendo el formato *Keep a Changelog*.

## [No publicado] — Fase 1: Fundamentos e Infraestructura

### Añadido
- Estructura base de monolito modular (`backend/apps/core/` y `frontend/dashboard/`).
- Backend con Python 3.12, Django 5.2.20, DRF 3.18.3, drf-spectacular 0.30.0 y Celery 5.7.0.
- Endpoint `/api/v1/health/` con verificación real de PostgreSQL y Redis + trazabilidad `X-Correlation-ID`.
- Utilidades transversales de multi-tenancy transaccional (`tenant_transaction`), cifrado autenticado `AES-256-GCM` con rotación de claves y logging JSON con redacción de secretos.
- Frontend inicial con React 19, TypeScript estricto, Vite, Tailwind CSS v4 y TanStack Query.
- Entornos Docker separados para desarrollo (`docker-compose.yml`), producción (`docker-compose.prod.yml`) y pruebas (`docker-compose.test.yml`).
- Pipeline CI inicial en GitHub Actions y documentación base (ADRs, guías de Docker y desarrollo).
- Ecosistema de Skills en `.agents/skills/` con registro auditado.
