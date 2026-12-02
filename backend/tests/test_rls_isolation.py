"""Pruebas reales de aislamiento PostgreSQL RLS usando un rol sin privilegios BYPASSRLS."""

import pytest
from django.db import DatabaseError, connection, transaction

from apps.audit.models import AuditLog
from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.organizations.models import Organization

_CREATE_RLS_ROLE_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_rls_test_role') THEN
        CREATE ROLE nexoflow_rls_test_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO nexoflow_rls_test_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON audit_auditlog TO nexoflow_rls_test_role;
"""

_DROP_RLS_ROLE_SQL = """
REVOKE ALL PRIVILEGES ON audit_auditlog FROM nexoflow_rls_test_role;
REVOKE USAGE ON SCHEMA public FROM nexoflow_rls_test_role;
DROP ROLE IF EXISTS nexoflow_rls_test_role;
"""


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_audit_logs_across_reused_connections():
    """Comprueba en PostgreSQL real que RLS impide leer o insertar filas de otro tenant."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS Org A", slug="rls-org-a")
    org_b = Organization.objects.create(name="RLS Org B", slug="rls-org-b")

    with tenant_transaction(org_a.id):
        record_audit_event("rls.event.a", organization=org_a, resource_type="org")
    with tenant_transaction(org_b.id):
        record_audit_event("rls.event.b", organization=org_b, resource_type="org")

    with connection.cursor() as cursor:
        cursor.execute(_CREATE_RLS_ROLE_SQL)

    try:
        # 1. Sin contexto de organización: solo se permiten filas con organization_id IS NULL
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_rls_test_role;")
            cursor.execute("SELECT action FROM audit_auditlog WHERE organization_id IS NOT NULL;")
            assert cursor.fetchall() == []

        # 2. Dentro de tenant_transaction(org_a): únicamente ve eventos de Org A
        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_rls_test_role;")
            cursor.execute("SELECT action FROM audit_auditlog WHERE organization_id IS NOT NULL;")
            actions_a = [row[0] for row in cursor.fetchall()]
            assert actions_a == ["rls.event.a"]

        # 3. Al salir de la transacción, la misma conexión reutilizada vuelve a estar aislada
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_rls_test_role;")
            cursor.execute("SELECT action FROM audit_auditlog WHERE organization_id IS NOT NULL;")
            assert cursor.fetchall() == []

        # 4. Dentro de tenant_transaction(org_b): ve Org B y WITH CHECK rechaza insertar para Org A
        with tenant_transaction(org_b.id):
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE nexoflow_rls_test_role;")
                cursor.execute(
                    "SELECT action FROM audit_auditlog WHERE organization_id IS NOT NULL;"
                )
                actions_b = [row[0] for row in cursor.fetchall()]
                assert actions_b == ["rls.event.b"]

            with pytest.raises(DatabaseError), connection.cursor() as cursor:
                cursor.execute("SET LOCAL ROLE nexoflow_rls_test_role;")
                AuditLog.objects.create(
                    organization_id=org_a.id,
                    action="rls.forbidden.cross_insert",
                )
    finally:
        with connection.cursor() as cursor:
            cursor.execute(_DROP_RLS_ROLE_SQL)
