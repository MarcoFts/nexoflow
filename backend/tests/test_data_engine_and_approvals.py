"""Pruebas de Fase 8: Data Engine declarativo, aprobaciones humanas, notificaciones y RLS."""

import pytest
from django.db import connection, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.data_engine.models import DataPipelineRun
from apps.data_engine.services import create_data_pipeline
from apps.execution.models import ExecutionStatus
from apps.identity.models import User
from apps.notifications.models import ApprovalStatus
from apps.notifications.services import create_notification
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
def test_data_engine_pipeline_normalization_quality_and_dag_integration():
    """Valida reglas declarativas, mask_pii, quality_score y uso en nodo Transform Data."""
    dev = User.objects.create_user(
        email="de_dev@example.com",
        full_name="DE Dev",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="DE Org", slug="de-org")
    Membership.objects.create(organization=org, user=dev, role=OrganizationRole.DEVELOPER)
    client = _auth_client_for(dev)

    pl_res = client.post(
        reverse("data-pipeline-list-create", kwargs={"org_id": org.id}),
        {
            "name": "Normalizar Pedidos",
            "rules_json": [
                {"field": "email", "operation": "normalize_email"},
                {"field": "amount", "operation": "to_number"},
                {"field": "tax_id", "operation": "mask_pii"},
            ],
            "quality_checks_json": [
                {"field": "email", "check": "required"},
                {"field": "email", "check": "type_check", "expected_type": "email"},
                {"field": "amount", "check": "min_value", "value": 10},
            ],
        },
        format="json",
    )
    assert pl_res.status_code == status.HTTP_201_CREATED
    pipeline_id = pl_res.json()["pipeline"]["id"]

    run_res = client.post(
        reverse("data-pipeline-run", kwargs={"org_id": org.id, "pipeline_id": pipeline_id}),
        {
            "records": [
                {"email": "  CLIENT@ACME.COM ", "amount": "250", "tax_id": "99887766"},
                {"email": "invalido", "amount": "5", "tax_id": "11223344"},
            ]
        },
        format="json",
    )
    assert run_res.status_code == status.HTTP_200_OK
    run_data = run_res.json()
    assert run_data["records_in"] == 2
    assert run_data["records_valid"] == 1
    assert run_data["records_invalid"] == 1
    assert run_data["quality_score"] == "50.00"
    assert run_data["normalized_records"][0]["email"] == "client@acme.com"
    assert run_data["normalized_records"][0]["amount"] == 250
    assert run_data["normalized_records"][0]["tax_id"] == "***7766"

    # Uso de pipeline_id dentro de nodo Transform Data en un DAG real
    wf_def = {
        "variables": [],
        "nodes": [
            {"id": "t1", "type": "trigger", "label": "Inicio", "config": {}},
            {
                "id": "tr1",
                "type": "transform_data",
                "label": "Limpiar",
                "config": {"pipeline_id": pipeline_id},
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "tr1"},
            {"id": "e2", "source": "tr1", "target": "end1"},
        ],
    }
    wf, _ = create_workflow(organization=org, actor=dev, name="DAG Data Engine", definition=wf_def)
    exec_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"email": "  VIP@ACME.COM ", "amount": "500", "tax_id": "12345678"}},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED
    assert exec_res.json()["execution"]["status"] == ExecutionStatus.COMPLETED
    tr_node = next(
        n for n in exec_res.json()["execution"]["node_executions"] if n["node_id"] == "tr1"
    )
    assert tr_node["output_json"]["transformed"]["email"] == "vip@acme.com"
    assert tr_node["output_json"]["quality_score"] == "100.00"


@pytest.mark.django_db(transaction=True)
def test_human_approval_resume_rejection_and_notifications():
    """Prueba pausa Waiting Approval, RBAC por rol requerido, reanudación DAG y rechazo."""
    operator = User.objects.create_user(
        email="app_op@example.com",
        full_name="App Op",
        password="NexoFlow#Secure2026!",
    )
    admin = User.objects.create_user(
        email="app_admin@example.com",
        full_name="App Admin",
        password="NexoFlow#Secure2026!",
    )
    viewer = User.objects.create_user(
        email="app_viewer@example.com",
        full_name="App Viewer",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Approval Org", slug="approval-org")
    Membership.objects.create(organization=org, user=operator, role=OrganizationRole.OPERATOR)
    Membership.objects.create(organization=org, user=admin, role=OrganizationRole.ADMIN)
    Membership.objects.create(organization=org, user=viewer, role=OrganizationRole.VIEWER)

    wf_def = {
        "variables": [],
        "nodes": [
            {"id": "t1", "type": "trigger", "label": "Inicio", "config": {}},
            {
                "id": "ap1",
                "type": "approval",
                "label": "Aprobación Gerencia",
                "config": {
                    "approver_role": "admin",
                    "instructions": "Validar monto extraordinario.",
                    "timeout_hours": 24,
                },
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "ap1"},
            {"id": "e2", "source": "ap1", "target": "end1"},
        ],
    }
    wf, _ = create_workflow(
        organization=org, actor=operator, name="Flujo Aprobación", definition=wf_def
    )

    op_client = _auth_client_for(operator)
    admin_client = _auth_client_for(admin)
    viewer_client = _auth_client_for(viewer)

    exec_res = op_client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"amount": 5000}},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED
    exec_id = exec_res.json()["execution"]["id"]
    assert exec_res.json()["execution"]["status"] == ExecutionStatus.WAITING_APPROVAL

    approvals_res = admin_client.get(reverse("approval-list", kwargs={"org_id": org.id}))
    assert approvals_res.status_code == status.HTTP_200_OK
    approval_id = approvals_res.json()["approvals"][0]["id"]

    # Viewer -> 403; Operator intentando aprobar algo que requiere admin -> 403
    decide_url = reverse("approval-decide", kwargs={"org_id": org.id, "approval_id": approval_id})
    assert (
        viewer_client.post(decide_url, {"decision": "approved"}, format="json").status_code == 403
    )
    assert op_client.post(decide_url, {"decision": "approved"}, format="json").status_code == 403

    # Admin aprueba -> reanuda DAG sin re-ejecutar trigger y completa end1
    ok_res = admin_client.post(
        decide_url,
        {"decision": "approved", "comment": "Autorizado"},
        format="json",
    )
    assert ok_res.status_code == status.HTTP_200_OK
    assert ok_res.json()["approval"]["status"] == ApprovalStatus.APPROVED
    assert ok_res.json()["approval"]["execution_status"] == ExecutionStatus.COMPLETED

    detail_res = admin_client.get(
        reverse("execution-detail", kwargs={"org_id": org.id, "execution_id": exec_id})
    )
    nodes = {n["node_id"]: n for n in detail_res.json()["execution"]["node_executions"]}
    assert nodes["t1"]["attempt_count"] == 1
    assert nodes["ap1"]["status"] == ExecutionStatus.COMPLETED
    assert nodes["end1"]["status"] == ExecutionStatus.COMPLETED

    # Notificaciones generadas y marcadas como leídas
    notif_res = admin_client.get(reverse("notification-list", kwargs={"org_id": org.id}))
    assert notif_res.status_code == status.HTTP_200_OK
    notif_id = notif_res.json()["notifications"][0]["id"]
    read_res = admin_client.post(
        reverse("notification-read", kwargs={"org_id": org.id, "notification_id": notif_id}),
        {},
        format="json",
    )
    assert read_res.status_code == status.HTTP_200_OK
    assert read_res.json()["notification"]["is_read"] is True

    # Segundo flujo para probar rechazo humano
    exec_res2 = op_client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"amount": 9999}},
        format="json",
    )
    assert exec_res2.status_code == status.HTTP_201_CREATED
    pending_apps = admin_client.get(
        reverse("approval-list", kwargs={"org_id": org.id}) + "?status=pending"
    ).json()["approvals"]
    rej_res = admin_client.post(
        reverse(
            "approval-decide",
            kwargs={"org_id": org.id, "approval_id": pending_apps[0]["id"]},
        ),
        {"decision": "rejected", "comment": "Fuera de presupuesto"},
        format="json",
    )
    assert rej_res.status_code == status.HTTP_200_OK
    assert rej_res.json()["approval"]["status"] == ApprovalStatus.REJECTED
    assert rej_res.json()["approval"]["execution_status"] == ExecutionStatus.CANCELLED


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_data_engine_and_notifications():
    """Comprueba RLS real en PostgreSQL para las 4 tablas de Fase 8."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS F8 A", slug="rls-f8-a")
    org_b = Organization.objects.create(name="RLS F8 B", slug="rls-f8-b")
    user = User.objects.create_user(
        email="rls_f8@example.com",
        full_name="RLS F8",
        password="NexoFlow#Secure2026!",
    )
    pl_a = create_data_pipeline(organization=org_a, actor=user, name="Pipeline A")
    create_data_pipeline(organization=org_b, actor=user, name="Pipeline B")
    with tenant_transaction(org_a.id):
        DataPipelineRun.objects.create(organization=org_a, pipeline=pl_a, records_in=1)
        create_notification(organization=org_a, title="Notif A", message="Solo A")

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_f8_rls_role'
                ) THEN
                    CREATE ROLE nexoflow_f8_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_f8_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON data_engine_datapipeline,
                   data_engine_datapipelinerun,
                   notifications_approvalrequest,
                   notifications_notification
                TO nexoflow_f8_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_f8_rls_role;")
            cursor.execute("SELECT name FROM data_engine_datapipeline;")
            assert cursor.fetchall() == []
            cursor.execute("SELECT title FROM notifications_notification;")
            assert cursor.fetchall() == []

        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_f8_rls_role;")
            cursor.execute("SELECT name FROM data_engine_datapipeline;")
            assert [r[0] for r in cursor.fetchall()] == ["Pipeline A"]
            cursor.execute("SELECT title FROM notifications_notification;")
            assert [r[0] for r in cursor.fetchall()] == ["Notif A"]
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES
                    ON data_engine_datapipeline,
                       data_engine_datapipelinerun,
                       notifications_approvalrequest,
                       notifications_notification
                    FROM nexoflow_f8_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_f8_rls_role;
                DROP ROLE IF EXISTS nexoflow_f8_rls_role;
                """
            )
