---
name: nexoflow-database
description: >-
  Convenciones de base de datos PostgreSQL 16 y migraciones Django seguras para NexoFlow.
  Complementa la skill global supabase-postgres-best-practices sin duplicarla. Usar al
  crear o alterar modelos, migraciones, índices o políticas RLS.
---

# Base de Datos y Migraciones de NexoFlow

> **Prerrequisito:** Consultar también la skill global `supabase-postgres-best-practices` para optimización de índices, consultas y diseño de tablas en PostgreSQL.

## Roles y aislamiento
- Separación de roles en producción: `nexoflow_migrator` (dueño del esquema) y `nexoflow_app` (sin `SUPERUSER` ni `BYPASSRLS`).
- Toda tabla de negocio perteneciente a una organización debe habilitar `ENABLE ROW LEVEL SECURITY` y `FORCE ROW LEVEL SECURITY` usando `NULLIF(current_setting('app.current_org_id', true), '')::uuid`.

## Migraciones seguras
1. Verificar siempre con `python manage.py makemigrations --check --dry-run` antes de cerrar cambios.
2. En tablas grandes existentes, evitar bloqueos prolongados: agregar columnas nullable primero, poblar por lotes y luego aplicar constraints/índices concurrentes.
3. Toda restricción `UniqueConstraint` en entidades de organización debe incluir `organization` en su alcance.
