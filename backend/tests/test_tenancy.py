"""Pruebas de aislamiento transaccional del contexto multi-tenant en PostgreSQL."""

import uuid

import pytest
from django.db import connection

from apps.core.tenancy import get_current_tenant_id, tenant_transaction


@pytest.mark.django_db(transaction=True)
def test_tenant_transaction_sets_and_resets_org_context_on_reused_connection():
    """Verifica que app.current_org_id solo exista dentro de la transacción y no se filtre."""
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())

    assert get_current_tenant_id() is None

    with tenant_transaction(org_a) as active_org:
        assert active_org == org_a
        if connection.vendor == "postgresql":
            assert get_current_tenant_id() == org_a

    # Al cerrar la transacción, la misma conexión reutilizada debe quedar limpia
    assert get_current_tenant_id() is None

    with tenant_transaction(org_b) as active_org_b:
        assert active_org_b == org_b
        if connection.vendor == "postgresql":
            assert get_current_tenant_id() == org_b

    assert get_current_tenant_id() is None


def test_tenant_transaction_rejects_invalid_uuid():
    """Debe rechazar identificadores de organización que no sean UUID válidos."""
    with pytest.raises(ValueError), tenant_transaction("no-es-un-uuid"):
        pass
