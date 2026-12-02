# ADR-002: Multi-Tenancy y PostgreSQL RLS por Transacción

- **Estado:** Aceptada
- **Fecha:** 2026-12-02

## Contexto
Al usar `CONN_MAX_AGE` o pools de conexiones en PostgreSQL, establecer variables de sesión con `SET` sin alcance transaccional puede filtrar contexto de una organización a otra en conexiones reutilizadas.

## Decisión
1. Usar roles separados de base de datos (`nexoflow_migrator` dueño del esquema y `nexoflow_app` sin `SUPERUSER` ni `BYPASSRLS`).
2. Aplicar `ENABLE ROW LEVEL SECURITY` y `FORCE ROW LEVEL SECURITY` con políticas *fail-closed* basadas en `NULLIF(current_setting('app.current_org_id', true), '')::uuid`.
3. Establecer el contexto únicamente mediante `tenant_transaction(organization_id)` (`apps/core/tenancy.py`), que abre `transaction.atomic()` y ejecuta `SELECT set_config('app.current_org_id', %s, true)` (`SET LOCAL`), limpiando el valor al finalizar la transacción.

## Consecuencias
- **Positivas:** Aislamiento garantizado a nivel de motor de base de datos incluso ante bugs de queryset o reutilización de conexiones.
- **Negativas / Mitigación:** Toda tarea Celery y vista multi-tenant debe abrir explícitamente `tenant_transaction(organization_id)`.
