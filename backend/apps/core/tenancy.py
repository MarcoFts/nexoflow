"""Gestión del contexto multi-tenant por transacción para PostgreSQL RLS."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from django.db import connection, transaction


def _validate_org_uuid(organization_id: uuid.UUID | str) -> str:
    """Valida que el identificador de organización sea un UUID válido."""
    return str(uuid.UUID(str(organization_id)))


@contextmanager
def tenant_transaction(organization_id: uuid.UUID | str) -> Iterator[str]:
    """Abre una transacción atómica fijando app.current_org_id solo para la transacción actual.

    Usa ``set_config(..., true)`` (equivalente a SET LOCAL) para que PostgreSQL
    limpie automáticamente el contexto al hacer COMMIT o ROLLBACK, evitando fugas
    de aislamiento cuando las conexiones se reutilizan en un pool.
    """
    org_id_str = _validate_org_uuid(organization_id)
    with transaction.atomic():
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [org_id_str])
        yield org_id_str


def get_current_tenant_id() -> str | None:
    """Consulta el valor actual de app.current_org_id en la conexión activa de PostgreSQL."""
    if connection.vendor != "postgresql":
        return None
    with connection.cursor() as cursor:
        cursor.execute("SELECT NULLIF(current_setting('app.current_org_id', true), '');")
        row = cursor.fetchone()
    return row[0] if row else None
