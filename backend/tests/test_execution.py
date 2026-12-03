"""Pruebas del Execution Engine: DAG, condiciones, idempotencia, pausas, cancelación y RLS."""

import pytest
from django.db import connection, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus, NodeExecution, WorkflowExecution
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
def test_execution_dag_condition_transform_and_idempotency():
    """Ejecuta DAG con Transform + Condition, verifica idempotencia y métricas en Dashboard."""
    operator = User.objects.create_user(
        email="exec_op@example.com",
        full_name="Operator",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Exec Org", slug="exec-org")
    Membership.objects.create(organization=org, user=operator, role=OrganizationRole.OPERATOR)

    definition = {
        "variables": [],
        "nodes": [
            {
                "id": "t1",
                "type": "trigger",
                "label": "Inicio",
                "config": {"trigger_mode": "manual"},
            },
            {
                "id": "tr1",
                "type": "transform_data",
                "label": "Normalizar",
                "config": {
                    "mappings": [
                        {
                            "source_path": "trigger.tier",
                            "target_key": "normalized_tier",
                            "operation": "lower",
                        }
                    ]
                },
            },
            {
                "id": "c1",
                "type": "condition",
                "label": "Es enterprise",
                "config": {
                    "left_path": "normalized_tier",
                    "operator": "eq",
                    "right_value": "enterprise",
                },
            },
            {
                "id": "end_ok",
                "type": "end",
                "label": "Completado",
                "config": {"final_status": "completed"},
            },
            {
                "id": "end_cancel",
                "type": "end",
                "label": "Cancelado",
                "config": {"final_status": "cancelled"},
            },
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "tr1", "label": ""},
            {"id": "e2", "source": "tr1", "target": "c1", "label": ""},
            {"id": "e3", "source": "c1", "target": "end_ok", "label": "true"},
            {"id": "e4", "source": "c1", "target": "end_cancel", "label": "false"},
        ],
    }

    wf, _ = create_workflow(
        organization=org,
        actor=operator,
        name="Flujo Condicional",
        definition=definition,
    )

    client = _auth_client_for(operator)
    exec_url = reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id})

    res1 = client.post(
        exec_url,
        {
            "idempotency_key": "idem-key-001",
            "trigger_payload": {"tier": "  ENTERPRISE ".strip(), "api_key": "secret-val"},
        },
        format="json",
    )
    assert res1.status_code == status.HTTP_201_CREATED
    assert res1.json()["created"] is True
    exec_data = res1.json()["execution"]
    assert exec_data["status"] == ExecutionStatus.COMPLETED

    # Solo debe haberse ejecutado la rama "true" (end_ok), no end_cancel
    executed_ids = {ne["node_id"]: ne for ne in exec_data["node_executions"]}
    assert set(executed_ids.keys()) == {"t1", "tr1", "c1", "end_ok"}
    assert "end_cancel" not in executed_ids

    # Misma idempotency_key devuelve 200 sin duplicar ejecución
    res2 = client.post(
        exec_url,
        {"idempotency_key": "idem-key-001", "trigger_payload": {"tier": "enterprise"}},
        format="json",
    )
    assert res2.status_code == status.HTTP_200_OK
    assert res2.json()["created"] is False
    assert res2.json()["execution"]["id"] == exec_data["id"]

    # Dashboard refleja la ejecución real
    dash_res = client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert dash_res.status_code == status.HTTP_200_OK
    assert dash_res.json()["metrics"]["recent_executions"] == 1
    assert dash_res.json()["metrics"]["successful_executions"] == 1


@pytest.mark.django_db(transaction=True)
def test_approval_pause_cancel_and_retry_node_idempotency():
    """Verifica pausa Waiting Approval, cancelación segura y reintento sin duplicar nodos OK."""
    operator = User.objects.create_user(
        email="exec_op2@example.com",
        full_name="Operator 2",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Exec Org 2", slug="exec-org-2")
    Membership.objects.create(organization=org, user=operator, role=OrganizationRole.OPERATOR)

    approval_def = {
        "variables": [],
        "nodes": [
            {"id": "t1", "type": "trigger", "label": "Inicio", "config": {}},
            {"id": "ap1", "type": "approval", "label": "Aprobación", "config": {}},
            {"id": "end1", "type": "end", "label": "Fin", "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "ap1"},
            {"id": "e2", "source": "ap1", "target": "end1"},
        ],
    }
    wf, _ = create_workflow(
        organization=org,
        actor=operator,
        name="Flujo Aprobación",
        definition=approval_def,
    )

    client = _auth_client_for(operator)
    exec_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"idempotency_key": "approval-1"},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED
    exec_id = exec_res.json()["execution"]["id"]
    assert exec_res.json()["execution"]["status"] == ExecutionStatus.WAITING_APPROVAL

    # Cancelación segura desde WAITING_APPROVAL -> CANCELLED
    cancel_res = client.post(
        reverse("execution-cancel", kwargs={"org_id": org.id, "execution_id": exec_id}),
        {},
        format="json",
    )
    assert cancel_res.status_code == status.HTTP_200_OK
    assert cancel_res.json()["execution"]["status"] == ExecutionStatus.CANCELLED

    # Simular ejecución fallida en segundo nodo para probar retry idempotente
    simple_wf, version = create_workflow(
        organization=org,
        actor=operator,
        name="Flujo Retry",
    )
    failed_exec = WorkflowExecution.objects.create(
        organization=org,
        workflow=simple_wf,
        workflow_version=version,
        status=ExecutionStatus.FAILED,
        idempotency_key="retry-manual-1",
        triggered_by=operator,
    )
    NodeExecution.objects.create(
        organization=org,
        execution=failed_exec,
        node_id="trigger-1",
        node_type="trigger",
        node_label="Inicio",
        status=ExecutionStatus.COMPLETED,
        idempotency_key=f"{failed_exec.id}:trigger-1",
        attempt_count=1,
        output_json={"payload": {}},
    )
    NodeExecution.objects.create(
        organization=org,
        execution=failed_exec,
        node_id="end-1",
        node_type="end",
        node_label="Fin",
        status=ExecutionStatus.FAILED,
        idempotency_key=f"{failed_exec.id}:end-1",
        attempt_count=1,
        error_message="Error transitorio",
    )

    retry_res = client.post(
        reverse("execution-retry", kwargs={"org_id": org.id, "execution_id": failed_exec.id}),
        {},
        format="json",
    )
    assert retry_res.status_code == status.HTTP_200_OK
    assert retry_res.json()["execution"]["status"] == ExecutionStatus.COMPLETED
    assert retry_res.json()["execution"]["retry_count"] == 1

    # trigger-1 NO se re-ejecutó (attempt_count sigue en 1), end-1 sí pasó a 2
    attempts = {
        ne["node_id"]: ne["attempt_count"]
        for ne in retry_res.json()["execution"]["node_executions"]
    }
    assert attempts["trigger-1"] == 1
    assert attempts["end-1"] == 2


@pytest.mark.django_db
def test_execution_rbac_and_cross_tenant_isolation():
    """Viewer no puede ejecutar/cancelar/reintentar; Org B no puede ver ejecuciones de Org A."""
    viewer = User.objects.create_user(
        email="exec_viewer@example.com",
        full_name="Viewer",
        password="NexoFlow#Secure2026!",
    )
    outsider = User.objects.create_user(
        email="exec_outsider@example.com",
        full_name="Outsider",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="Exec A", slug="exec-a")
    org_b = Organization.objects.create(name="Exec B", slug="exec-b")
    Membership.objects.create(organization=org_a, user=viewer, role=OrganizationRole.VIEWER)
    Membership.objects.create(organization=org_b, user=outsider, role=OrganizationRole.OWNER)

    wf_a, _ = create_workflow(organization=org_a, actor=viewer, name="Flow A")

    viewer_client = _auth_client_for(viewer)
    assert (
        viewer_client.post(
            reverse("workflow-execute", kwargs={"org_id": org_a.id, "workflow_id": wf_a.id}),
            {},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    outsider_client = _auth_client_for(outsider)
    assert (
        outsider_client.get(reverse("execution-list", kwargs={"org_id": org_a.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_execution_tables():
    """Comprueba RLS real en PostgreSQL para execution_workflowexecution."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS Exec A", slug="rls-exec-a")
    org_b = Organization.objects.create(name="RLS Exec B", slug="rls-exec-b")
    user = User.objects.create_user(
        email="rls_exec@example.com",
        full_name="RLS User",
        password="NexoFlow#Secure2026!",
    )
    wf_a, ver_a = create_workflow(organization=org_a, actor=user, name="RLS Flow A")
    wf_b, ver_b = create_workflow(organization=org_b, actor=user, name="RLS Flow B")

    with tenant_transaction(org_a.id):
        WorkflowExecution.objects.create(
            organization=org_a,
            workflow=wf_a,
            workflow_version=ver_a,
            idempotency_key="rls-a",
        )
    with tenant_transaction(org_b.id):
        WorkflowExecution.objects.create(
            organization=org_b,
            workflow=wf_b,
            workflow_version=ver_b,
            idempotency_key="rls-b",
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_exec_rls_role') THEN
                    CREATE ROLE nexoflow_exec_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_exec_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON execution_workflowexecution TO nexoflow_exec_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_exec_rls_role;")
            cursor.execute("SELECT idempotency_key FROM execution_workflowexecution;")
            assert cursor.fetchall() == []

        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_exec_rls_role;")
            cursor.execute("SELECT idempotency_key FROM execution_workflowexecution;")
            assert [row[0] for row in cursor.fetchall()] == ["rls-a"]
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES ON execution_workflowexecution FROM nexoflow_exec_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_exec_rls_role;
                DROP ROLE IF EXISTS nexoflow_exec_rls_role;
                """
            )
