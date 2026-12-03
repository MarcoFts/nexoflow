"""Utilidades SQL para habilitar políticas Row-Level Security (RLS) en PostgreSQL."""

import re

_VALID_IDENTIFIER_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _validate_table_name(table_name: str) -> str:
    """Valida el nombre de tabla para evitar inyección en DDL de migraciones."""
    if not _VALID_IDENTIFIER_RE.match(table_name):
        raise ValueError(f"Nombre de tabla inválido para política RLS: {table_name}")
    return table_name


def enable_tenant_rls_sql(table_name: str, *, allow_null_org: bool = False) -> str:
    """Genera el DDL para habilitar y forzar RLS fail-closed por organización.

    La expresión `SELECT NULLIF(...)` envuelve la lectura del parámetro para que
    PostgreSQL evalúe el contexto una vez por consulta y optimice el plan.
    """
    tbl = _validate_table_name(table_name)
    policy_name = f"{tbl}_tenant_isolation"
    if allow_null_org:
        condition = (
            "(organization_id IS NULL OR organization_id = "
            "(SELECT NULLIF(current_setting('app.current_org_id', true), '')::uuid))"
        )
    else:
        condition = (
            "organization_id = "
            "(SELECT NULLIF(current_setting('app.current_org_id', true), '')::uuid)"
        )

    return f"""
        ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;
        ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS {policy_name} ON {tbl};
        CREATE POLICY {policy_name} ON {tbl}
            FOR ALL
            USING ({condition})
            WITH CHECK ({condition});
    """


def disable_tenant_rls_sql(table_name: str) -> str:
    """Genera el DDL inverso para revertir la política RLS en rollbacks."""
    tbl = _validate_table_name(table_name)
    policy_name = f"{tbl}_tenant_isolation"
    return f"""
        DROP POLICY IF EXISTS {policy_name} ON {tbl};
        ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;
        ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;
    """
