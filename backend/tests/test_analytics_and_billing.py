"""Pruebas de Fase 9: Analytics avanzado, Billing SaaS, cuotas, RBAC y RLS."""

import pytest
from django.db import connection, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.billing.models import PlanTier, UsageRecord
from apps.billing.services import get_or_create_subscription
from apps.core.tenancy import tenant_transaction
from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole
from apps.workflows.services import create_workflow


def _auth_client_for(user: User) -> APIClient:
    """Autentica un APIClient mediante login real."""
    client = APIClient()
    res = client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")
    return client


@pytest.mark.django_db(transaction=True)
def test_analytics_report_billing_plan_upgrade_and_snapshot():
    """Verifica analítica histórica, cambio a Growth, reflejo en Dashboard y snapshot."""
    owner = User.objects.create_user(
        email="f9_owner@example.com",
        full_name="F9 Owner",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="F9 Org", slug="f9-org")
    Membership.objects.create(organization=org, user=owner, role=OrganizationRole.OWNER)
    client = _auth_client_for(owner)

    wf, _ = create_workflow(organization=org, actor=owner, name="Flujo Métricas")
    exec_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"ok": True}},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED

    # Reporte Analytics 30 días
    report_res = client.get(
        reverse("organization-analytics-report", kwargs={"org_id": org.id}) + "?days=30"
    )
    assert report_res.status_code == status.HTTP_200_OK
    report = report_res.json()
    assert report["kpis"]["total_executions"] == 1
    assert report["kpis"]["completed_executions"] == 1
    assert report["kpis"]["success_rate_pct"] == 100.0
    assert len(report["daily_series"]) == 1
    assert any(row["node_type"] == "trigger" for row in report["node_performance"])
    assert report["top_workflows"][0]["workflow_name"] == "Flujo Métricas"

    # Billing inicializa Starter automáticamente
    bill_res = client.get(reverse("billing-overview", kwargs={"org_id": org.id}))
    assert bill_res.status_code == status.HTTP_200_OK
    assert bill_res.json()["subscription"]["plan_tier"] == PlanTier.STARTER
    assert bill_res.json()["usage"]["executions_used"] == 1

    # Cambio de plan a Growth
    plan_res = client.post(
        reverse("billing-change-plan", kwargs={"org_id": org.id}),
        {"plan_tier": PlanTier.GROWTH, "billing_email": "billing@f9.com"},
        format="json",
    )
    assert plan_res.status_code == status.HTTP_200_OK
    assert plan_res.json()["subscription"]["plan_tier"] == PlanTier.GROWTH
    assert plan_res.json()["subscription"]["executions_limit"] == 25000

    # Dashboard refleja el nuevo plan y límite
    dash_res = client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert dash_res.status_code == status.HTTP_200_OK
    assert dash_res.json()["resource_usage"]["plan"] == "Growth"
    assert dash_res.json()["resource_usage"]["executions_limit"] == 25000

    # Corte mensual auditable
    snap_res = client.post(
        reverse("billing-usage-snapshot", kwargs={"org_id": org.id}),
        {},
        format="json",
    )
    assert snap_res.status_code == status.HTTP_201_CREATED
    assert len(snap_res.json()["usage_records"]) == 4


@pytest.mark.django_db
def test_billing_rbac_and_cross_tenant_isolation():
    """Solo Owner/Admin cambian plan; Viewer/Dev/Operator -> 403; Org B aislada."""
    viewer = User.objects.create_user(
        email="f9_viewer@example.com",
        full_name="Viewer",
        password="NexoFlow#Secure2026!",
    )
    dev = User.objects.create_user(
        email="f9_dev@example.com",
        full_name="Developer",
        password="NexoFlow#Secure2026!",
    )
    outsider = User.objects.create_user(
        email="f9_outsider@example.com",
        full_name="Outsider",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="F9 A", slug="f9-a")
    org_b = Organization.objects.create(name="F9 B", slug="f9-b")
    Membership.objects.create(organization=org_a, user=viewer, role=OrganizationRole.VIEWER)
    Membership.objects.create(organization=org_a, user=dev, role=OrganizationRole.DEVELOPER)
    Membership.objects.create(organization=org_b, user=outsider, role=OrganizationRole.OWNER)

    for u in (viewer, dev):
        c = _auth_client_for(u)
        assert (
            c.post(
                reverse("billing-change-plan", kwargs={"org_id": org_a.id}),
                {"plan_tier": PlanTier.ENTERPRISE},
                format="json",
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )

    outsider_client = _auth_client_for(outsider)
    assert (
        outsider_client.get(reverse("billing-overview", kwargs={"org_id": org_a.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        outsider_client.get(
            reverse("organization-analytics-report", kwargs={"org_id": org_a.id})
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_billing_tables():
    """Comprueba RLS real en PostgreSQL para billing_subscription y billing_usagerecord."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS F9 A", slug="rls-f9-a")
    org_b = Organization.objects.create(name="RLS F9 B", slug="rls-f9-b")
    get_or_create_subscription(org_a)
    get_or_create_subscription(org_b)
    with tenant_transaction(org_a.id):
        UsageRecord.objects.create(
            organization=org_a,
            metric_name="executions",
            quantity=42,
            period_label="2026-12",
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_f9_rls_role'
                ) THEN
                    CREATE ROLE nexoflow_f9_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_f9_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON billing_subscription, billing_usagerecord
                TO nexoflow_f9_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_f9_rls_role;")
            cursor.execute("SELECT plan_tier FROM billing_subscription;")
            assert cursor.fetchall() == []
            cursor.execute("SELECT quantity FROM billing_usagerecord;")
            assert cursor.fetchall() == []

        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_f9_rls_role;")
            cursor.execute("SELECT plan_tier FROM billing_subscription;")
            assert [r[0] for r in cursor.fetchall()] == ["starter"]
            cursor.execute("SELECT quantity FROM billing_usagerecord;")
            assert [r[0] for r in cursor.fetchall()] == [42]
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES
                    ON billing_subscription, billing_usagerecord
                    FROM nexoflow_f9_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_f9_rls_role;
                DROP ROLE IF EXISTS nexoflow_f9_rls_role;
                """
            )
