"""Pruebas integrales de la Fase 14: Testing de Workflows, W3C Trace Context y Prometheus."""

import json
import logging

import pytest
from django.db import connection, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.logging import CorrelationIdFilter, JsonLogFormatter
from apps.core.observability import get_trace_id
from apps.core.tenancy import tenant_transaction
from apps.execution.tasks import execute_workflow_task
from apps.identity.models import User
from apps.organizations.services import create_organization
from apps.workflows.models import Workflow, WorkflowTestCase, WorkflowTestRun, WorkflowVersion


def _auth_client(email: str, *, is_platform_admin: bool = False) -> tuple[APIClient, User]:
    user = User.objects.create_user(
        email=email,
        password="SuperSecurePass123!",
        full_name="Phase 14 Tester",
        is_email_verified=True,
        is_platform_admin=is_platform_admin,
    )
    client = APIClient()
    res = client.post(
        "/api/v1/auth/login/",
        {"email": email, "password": "SuperSecurePass123!"},
        format="json",
    )
    assert res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access_token']}")
    return client, user


def _sample_definition() -> dict:
    return {
        "variables": [],
        "nodes": [
            {
                "id": "trigger-1",
                "type": "trigger",
                "label": "Inicio",
                "position": {"x": 50, "y": 100},
                "config": {"trigger_mode": "manual"},
            },
            {
                "id": "http-1",
                "type": "http_request",
                "label": "Consultar ERP",
                "position": {"x": 250, "y": 100},
                "config": {"method": "GET", "url": "https://unreachable.invalid/api"},
            },
            {
                "id": "end-1",
                "type": "end",
                "label": "Fin",
                "position": {"x": 450, "y": 100},
                "config": {"final_status": "completed"},
            },
        ],
        "edges": [
            {"id": "e1", "source": "trigger-1", "target": "http-1", "label": ""},
            {"id": "e2", "source": "http-1", "target": "end-1", "label": ""},
        ],
    }


@pytest.mark.django_db
def test_workflow_sandbox_unit_testing_and_activation_gate(monkeypatch):
    """Valida WorkflowTestCase en sandbox con mocks, aserciones y gate de activación."""
    # Garantizar que nunca se dispare tráfico HTTP externo durante el sandbox test
    monkeypatch.setattr(
        "apps.integrations.ssrf.safe_https_request",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("No debe haber llamadas externas")),
    )

    client, user = _auth_client("wf.tester@acme.cl")
    org, _ = create_organization(actor=user, name="Acme Testing")

    create_wf = client.post(
        f"/api/v1/organizations/{org.id}/workflows/",
        {"name": "ERP Flow", "definition": _sample_definition()},
        format="json",
    )
    assert create_wf.status_code == 201
    wf_id = create_wf.data["workflow"]["id"]

    # Activar gate require_passing_tests_to_activate
    gate_res = client.patch(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/",
        {"require_passing_tests_to_activate": True},
        format="json",
    )
    assert gate_res.status_code == 200
    assert gate_res.data["workflow"]["require_passing_tests_to_activate"] is True

    # Intentar activar sin tests aprobados debe fallar con 400
    blocked_act = client.patch(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/",
        {"status": "active"},
        format="json",
    )
    assert blocked_act.status_code == 400

    # Crear caso de prueba con mock para http-1 y aserción sobre nodes.http-1.score
    tc_res = client.post(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/tests/",
        {
            "name": "ERP mock aprobado",
            "trigger_payload_json": {"order_id": "ORD-1"},
            "node_mocks_json": {"http-1": {"status_code": 200, "score": 95}},
            "assertions_json": [
                {"path": "status", "operator": "eq", "expected": "completed"},
                {"path": "nodes.http-1.score", "operator": "gte", "expected": 80},
            ],
        },
        format="json",
    )
    assert tc_res.status_code == 201

    # Ejecutar suite sandbox
    run_res = client.post(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/tests/run/",
        {},
        format="json",
    )
    assert run_res.status_code == 200
    assert run_res.data["all_passed"] is True
    assert run_res.data["passed_count"] == 1

    # Ahora activar v1 debe permitirse
    ok_act = client.patch(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/",
        {"status": "active"},
        format="json",
    )
    assert ok_act.status_code == 200
    assert ok_act.data["workflow"]["status"] == "active"

    # Crear nueva versión v2 sin ejecutar tests bloquea re-activación hasta correr suite
    v2_res = client.post(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/versions/",
        {"definition": _sample_definition(), "changelog": "v2 sin tests"},
        format="json",
    )
    assert v2_res.status_code == 201
    blocked_v2 = client.patch(
        f"/api/v1/organizations/{org.id}/workflows/{wf_id}/",
        {"status": "active"},
        format="json",
    )
    assert blocked_v2.status_code == 400


@pytest.mark.django_db
def test_w3c_traceparent_propagation_in_http_logs_and_celery(monkeypatch):
    """Valida propagación W3C traceparent en HTTP, JsonLogFormatter y tarea Celery."""
    client, user = _auth_client("trace.tester@acme.cl")
    org, _ = create_organization(actor=user, name="Acme Tracing")

    incoming_trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    incoming_tp = f"00-{incoming_trace_id}-00f067aa0ba902b7-01"

    health_res = client.get("/api/v1/health/", HTTP_TRACEPARENT=incoming_tp)
    assert health_res.status_code == 200
    assert health_res.headers["X-Trace-ID"] == incoming_trace_id
    assert health_res.headers["traceparent"].startswith(f"00-{incoming_trace_id}-")
    assert health_res.json()["observability"]["otel_enabled"] is True

    # Verificar que trace_context propaga trace_id hacia JsonLogFormatter y Celery
    observed: dict[str, str | None] = {}

    def fake_run_execution(*, organization_id: str, execution_id: str):
        observed["celery_trace_id"] = get_trace_id()
        record = logging.LogRecord(
            name="nexoflow.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Ejecución trazada",
            args=(),
            exc_info=None,
        )
        CorrelationIdFilter().filter(record)
        observed["log_json"] = JsonLogFormatter().format(record)

        class DummyExec:
            status = "completed"

        return DummyExec()

    monkeypatch.setattr("apps.execution.tasks.run_workflow_execution", fake_run_execution)
    execute_workflow_task(str(org.id), "00000000-0000-0000-0000-000000000001", incoming_tp)

    assert observed["celery_trace_id"] == incoming_trace_id
    parsed_log = json.loads(observed["log_json"] or "{}")
    assert parsed_log["trace_id"] == incoming_trace_id


@pytest.mark.django_db
def test_prometheus_metrics_endpoint_auth_and_metric_families():
    """Valida protección de /api/v1/metrics/ y exposición de las 8 métricas requeridas."""
    client, _user = _auth_client("regular.metrics@acme.cl")
    admin_client, _admin = _auth_client("admin.metrics@acme.cl", is_platform_admin=True)

    with override_settings(DEBUG=False, NEXOFLOW_METRICS_TOKEN="prom-secret-token-2026"):
        denied = client.get("/api/v1/metrics/")
        assert denied.status_code == 403

        token_ok = APIClient().get(
            "/api/v1/metrics/",
            HTTP_X_METRICS_TOKEN="prom-secret-token-2026",
        )
        assert token_ok.status_code == 200
        body = token_ok.content.decode("utf-8")

        admin_ok = admin_client.get("/api/v1/metrics/")
        assert admin_ok.status_code == 200

    for metric_name in (
        "nexoflow_workflow_executions_total",
        "nexoflow_node_duration_seconds",
        "nexoflow_ai_cache_hits_total",
        "nexoflow_ai_fallback_total",
        "nexoflow_pii_entities_masked_total",
        "nexoflow_dlq_pending_events",
        "nexoflow_egress_blocked_total",
        "nexoflow_workflow_test_runs_total",
    ):
        assert metric_name in body


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_workflow_testing_tables():
    """Verifica aislamiento RLS en workflows_workflowtestcase y workflows_workflowtestrun."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    _, user = _auth_client("rls14.owner@acme.cl")
    org_a, _ = create_organization(actor=user, name="RLS14 Org A")
    org_b, _ = create_organization(actor=user, name="RLS14 Org B")

    with tenant_transaction(org_a.id):
        wf = Workflow.objects.create(organization=org_a, name="WF RLS14", slug="wf-rls14")
        ver = WorkflowVersion.objects.create(
            organization=org_a,
            workflow=wf,
            version_number=1,
            definition_json=_sample_definition(),
            is_valid=True,
        )
        tc = WorkflowTestCase.objects.create(
            organization=org_a, workflow=wf, name="TC A", assertions_json=[]
        )
        WorkflowTestRun.objects.create(
            organization=org_a,
            workflow=wf,
            workflow_version=ver,
            test_case=tc,
            passed=True,
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_wf14_rls_role'
                ) THEN
                    CREATE ROLE nexoflow_wf14_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_wf14_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON workflows_workflowtestcase, workflows_workflowtestrun
                TO nexoflow_wf14_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_wf14_rls_role;")
            cursor.execute("SELECT set_config('app.current_org_id', '', true);")
            assert WorkflowTestCase.objects.count() == 0
            assert WorkflowTestRun.objects.count() == 0

            cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [str(org_b.id)])
            assert WorkflowTestCase.objects.count() == 0
            assert WorkflowTestRun.objects.count() == 0

            cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [str(org_a.id)])
            assert WorkflowTestCase.objects.count() == 1
            assert WorkflowTestRun.objects.count() == 1
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES ON workflows_workflowtestcase, workflows_workflowtestrun
                FROM nexoflow_wf14_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_wf14_rls_role;
                DROP ROLE IF EXISTS nexoflow_wf14_rls_role;
                """
            )
