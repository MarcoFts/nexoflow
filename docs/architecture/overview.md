# Arquitectura General de NexoFlow

## 1. Monolito Modular

NexoFlow adopta una arquitectura de **monolito modular** en Django 5.2 LTS. Cada dominio de negocio reside en `backend/apps/<modulo>/` con fronteras estrictas:

- **Transversal:** `core` (multi-tenancy transaccional, cifrado, logging JSON, middleware, healthcheck).
- **Módulos de dominio (por fases):** `identity`, `organizations`, `workflows`, `execution`, `integrations`, `intelligence`, `data_engine`, `audit`, `analytics`, `billing`, `notifications`.

La comunicación entre módulos se realiza exclusivamente mediante interfaces de servicio (`services.py` / `selectors.py`), evitando el acoplamiento directo entre modelos internos o vistas.

## 2. Topología de Infraestructura

- **Red `frontend_net`:** conecta `frontend` y `backend`.
- **Red `backend_net` (`internal: true`):** aísla `db` (PostgreSQL 16), `redis` (Redis 7) y `celery_worker` sin exposición directa de puertos al host.
- **Trazabilidad:** `CorrelationIdMiddleware` propaga `X-Correlation-ID` a respuestas HTTP y registros JSON estructurados.
