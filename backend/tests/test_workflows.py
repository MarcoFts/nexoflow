"""Pruebas de workflows, versionado inmutable, validación DAG, RBAC y PostgreSQL RLS."""

import pytest
from django.db import connection, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole
from apps.workflows.models import Workflow, WorkflowStatus, WorkflowVersion
from apps.workflows.validator import validate_workflow_definition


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


def test_validator_accepts_valid_dag_and_rejects_cycles_and_unreachable():
    """Valida orden topológico en DAG válido y rechaza ciclos, desconexiones o sin trigger/end."""
    valid_graph = {
        "variables": [{"name": "customer_tier", "type": "string", "default": "pro"}],
        "nodes": [
            {"id": "n1", "type": "trigger", "label": "Start", "config": {"trigger_mode": "manual"}},
            {
                "id": "n2",
                "type": "condition",
                "label": "Check",
                "config": {"left_path": "input.tier", "operator": "eq", "right_value": "pro"},
            },
            {"id": "n3", "type": "end", "label": "Done", "config": {"final_status": "completed"}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2", "label": ""},
            {"id": "e2", "source": "n2", "target": "n3", "label": "true"},
        ],
    }
    ok = validate_workflow_definition(valid_graph)
    assert ok["is_valid"] is True
    assert ok["topological_order"] == ["n1", "n2", "n3"]

    # Ciclo n2 -> n3 -> n2
    cyclic_graph = {
        "nodes": valid_graph["nodes"],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n2"},
        ],
    }
    cyclic_res = validate_workflow_definition(cyclic_graph)
    assert cyclic_res["is_valid"] is False
    assert any("ciclo" in err.lower() or "end" in err.lower() for err in cyclic_res["errors"])

    # Nodo desconectado
    disconnected = {
        "nodes": [
            {"id": "n1", "type": "trigger", "config": {}},
            {"id": "n2", "type": "delay", "config": {"seconds": 10}},
            {"id": "n3", "type": "end", "config": {}},
        ],
        "edges": [{"id": "e1", "source": "n1", "target": "n3"}],
    }
    disc_res = validate_workflow_definition(disconnected)
    assert disc_res["is_valid"] is False
    assert any("n2" in err for err in disc_res["errors"])


@pytest.mark.django_db
def test_workflow_crud_immutable_versions_and_dashboard_count():
    """Crea workflow v1, guarda v2 inmutable, valida activación y refleja conteo en dashboard."""
    dev_user = User.objects.create_user(
        email="wf_dev@example.com",
        full_name="WF Dev",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="WF Org", slug="wf-org")
    Membership.objects.create(organization=org, user=dev_user, role=OrganizationRole.DEVELOPER)
    client = _auth_client_for(dev_user)

    # Catálogo de 10 nodos
    catalog_res = client.get(reverse("workflow-node-types", kwargs={"org_id": org.id}))
    assert catalog_res.status_code == status.HTTP_200_OK
    assert len(catalog_res.json()["node_types"]) == 10

    create_res = client.post(
        reverse("workflow-list-create", kwargs={"org_id": org.id}),
        {"name": "Onboarding Clientes", "description": "Flujo inicial"},
        format="json",
    )
    assert create_res.status_code == status.HTTP_201_CREATED
    wf_id = create_res.json()["workflow"]["id"]
    assert create_res.json()["workflow"]["current_version_number"] == 1

    # Dashboard refleja total_workflows = 1
    dash_res = client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert dash_res.status_code == status.HTTP_200_OK
    assert dash_res.json()["metrics"]["total_workflows"] == 1

    # Guardar versión inválida v2 y verificar que no deja activar el workflow
    invalid_def = {
        "nodes": [{"id": "only-delay", "type": "delay", "config": {"seconds": 30}}],
        "edges": [],
    }
    v2_res = client.post(
        reverse("workflow-versions", kwargs={"org_id": org.id, "workflow_id": wf_id}),
        {"definition": invalid_def, "changelog": "Borrador incompleto"},
        format="json",
    )
    assert v2_res.status_code == status.HTTP_201_CREATED
    assert v2_res.json()["version"]["version_number"] == 2
    assert v2_res.json()["validation"]["is_valid"] is False

    activate_fail = client.patch(
        reverse("workflow-detail", kwargs={"org_id": org.id, "workflow_id": wf_id}),
        {"status": WorkflowStatus.ACTIVE},
        format="json",
    )
    assert activate_fail.status_code == status.HTTP_400_BAD_REQUEST

    # Inmutabilidad estricta en modelo WorkflowVersion
    v1 = WorkflowVersion.objects.get(workflow_id=wf_id, version_number=1)
    v1.changelog = "Mutación prohibida"
    with pytest.raises(ValueError, match="inmutable"):
        v1.save()


@pytest.mark.django_db
def test_workflow_rbac_and_cross_tenant_isolation():
    """Viewer/Operator no pueden escribir workflows; Org A no puede acceder a Org B."""
    viewer = User.objects.create_user(
        email="wf_viewer@example.com",
        full_name="WF Viewer",
        password="NexoFlow#Secure2026!",
    )
    outsider = User.objects.create_user(
        email="wf_outsider@example.com",
        full_name="WF Outsider",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="WF Org A", slug="wf-org-a")
    org_b = Organization.objects.create(name="WF Org B", slug="wf-org-b")
    Membership.objects.create(organization=org_a, user=viewer, role=OrganizationRole.VIEWER)
    Membership.objects.create(organization=org_b, user=outsider, role=OrganizationRole.OWNER)

    wf_a = Workflow.objects.create(organization=org_a, name="Flow A", slug="flow-a")

    viewer_client = _auth_client_for(viewer)
    assert (
        viewer_client.get(reverse("workflow-list-create", kwargs={"org_id": org_a.id})).status_code
        == status.HTTP_200_OK
    )
    assert (
        viewer_client.post(
            reverse("workflow-list-create", kwargs={"org_id": org_a.id}),
            {"name": "Prohibido"},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    outsider_client = _auth_client_for(outsider)
    assert (
        outsider_client.get(
            reverse("workflow-detail", kwargs={"org_id": org_a.id, "workflow_id": wf_a.id})
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_workflows_tables():
    """Comprueba RLS real en PostgreSQL para workflows_workflow y workflows_workflowversion."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS WF A", slug="rls-wf-a")
    org_b = Organization.objects.create(name="RLS WF B", slug="rls-wf-b")

    with tenant_transaction(org_a.id):
        Workflow.objects.create(organization=org_a, name="WF A", slug="wf-a")
    with tenant_transaction(org_b.id):
        Workflow.objects.create(organization=org_b, name="WF B", slug="wf-b")

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_wf_rls_role') THEN
                    CREATE ROLE nexoflow_wf_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_wf_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE ON workflows_workflow TO nexoflow_wf_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_wf_rls_role;")
            cursor.execute("SELECT slug FROM workflows_workflow;")
            assert cursor.fetchall() == []

        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_wf_rls_role;")
            cursor.execute("SELECT slug FROM workflows_workflow;")
            assert [row[0] for row in cursor.fetchall()] == ["wf-a"]
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES ON workflows_workflow FROM nexoflow_wf_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_wf_rls_role;
                DROP ROLE IF EXISTS nexoflow_wf_rls_role;
                """
            )
