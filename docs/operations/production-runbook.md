# Runbook de Producción — NexoFlow v1.0.0

## 1. Requisitos previos y variables obligatorias

Copiar `.env.example` y definir valores aleatorios fuertes antes de levantar `docker-compose.prod.yml`:
- `DJANGO_SECRET_KEY`: mínimo 32 caracteres aleatorios (sin prefijo `unsafe-`).
- `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`: dominios explícitos HTTPS (sin `*`).
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`: usar en producción el rol `nexoflow_app` (sin `SUPERUSER` ni `BYPASSRLS`) para tráfico HTTP/Celery y `nexoflow_migrator` para migraciones.
- `REDIS_PASSWORD`: contraseña obligatoria en Redis.
- `NEXOFLOW_ACTIVE_KEY_ID` y `NEXOFLOW_ENCRYPTION_KEYS_JSON`: anillo JSON de claves `AES-256-GCM` de 32 bytes en base64 urlsafe.

## 2. Despliegue y verificación inicial

```bash
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml exec -T backend python manage.py migrate --noinput
docker compose -f docker-compose.prod.yml exec -T backend python manage.py verify_rls
```

## 3. Sondas de observabilidad

- **Liveness:** `GET /api/v1/live/` → `200 {"status": "alive", "version": "1.0.0"}`.
- **Health:** `GET /api/v1/health/` → verifica PostgreSQL y Redis (`200` / `503`).
- **Readiness:** `GET /api/v1/ready/` → verifica PostgreSQL, Redis y anillo de claves `EnvKeyProvider` (`200` / `503`).

## 4. Rotación de claves `AES-256-GCM` sin downtime

1. Añadir la nueva clave (`v2`) junto a la existente (`v1`) en `NEXOFLOW_ENCRYPTION_KEYS_JSON` y actualizar `NEXOFLOW_ACTIVE_KEY_ID=v2`.
2. Reiniciar `backend` y `celery_worker` para cargar el nuevo keyring.
3. Invocar `POST /api/v1/organizations/<org_id>/integrations/<integration_id>/rotate-secrets/` para recifrar registros existentes hacia `v2`.
4. Retirar `v1` del keyring únicamente cuando ningún registro activo referencie `secret_key_version="v1"`.

## 5. Respaldo y recuperación PostgreSQL

- Respaldo lógico consistente: `pg_dump -Fc -U <usuario> <bd> > nexoflow_backup.dump`.
- Tras restaurar una copia, ejecutar siempre `python manage.py verify_rls` para confirmar políticas RLS activas y forzadas en las 17 tablas multi-tenant.
