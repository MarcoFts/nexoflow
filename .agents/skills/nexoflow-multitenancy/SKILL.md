---
name: nexoflow-multitenancy
description: >-
  Reglas de aislamiento multiempresa, contexto RLS por transacción y RBAC de 6 roles en
  NexoFlow. Usar en cualquier endpoint, modelo, queryset o tarea Celery que acceda a
  datos pertenecientes a una organización.
---

# Multi-Tenancy y RBAC en NexoFlow

## Aislamiento estricto
1. Nunca confiar en un `organization_id` enviado en el body sin validar `Membership(user, organization, is_active=True)` en el backend.
2. Usar `tenant_transaction(organization_id)` (`apps/core/tenancy.py`), que abre `transaction.atomic()` y ejecuta `SELECT set_config('app.current_org_id', %s, true)` (`SET LOCAL`). Al terminar la transacción, PostgreSQL limpia la variable automáticamente evitando fugas en conexiones reutilizadas.
3. En tareas Celery, pasar `organization_id` como string UUID y abrir `tenant_transaction(organization_id)` antes de consultar la base de datos.

## Roles RBAC oficiales
1. `Platform Admin`
2. `Organization Owner`
3. `Organization Admin`
4. `Workflow Developer`
5. `Operator`
6. `Viewer`

## Prueba obligatoria
- Todo endpoint multi-tenant debe incluir pruebas automatizadas de acceso cruzado (Organización A intentando leer/modificar recursos de Organización B -> `403`/`404`) y verificación con conexiones reutilizadas.
