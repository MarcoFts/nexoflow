"""Pruebas integrales de Fase 11: SSE Live Canvas, Time-Travel Replay, Cron Multi-Tenant y DLQ."""

from datetime import UTC, datetime, timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.execution.models import (
    DeadLetterEvent,
    DeadLetterStatus,
    ExecutionMode,
    ExecutionStatus,
    NodeExecution,
    WorkflowExecution,
)
from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole
from apps.workflows.cron import compute_next_run, validate_cron_expression, validate_timezone
from apps.workflows.models import WorkflowSchedule, WorkflowStatus
from apps.workflows.services import create_workflow, create_workflow_version, update_workflow
from apps.workflows.tasks import dispatch_due_schedules_task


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


def _create_active_workflow(org: Organization, user: User, definition: dict | None = None):
    """Crea y activa un workflow con definición DAG válida."""
    wf, _ = create_workflow(organization=org, actor=user, name="Flujo Fase 11", description="Test")
    if definition is not None:
        create_workflow_version(
            organization=org,
            workflow=wf,
            actor=user,
            definition=definition,
            changelog="v2",
        )
    return update_workflow(
        organization=org,
        workflow=wf,
        actor=user,
        data={"status": WorkflowStatus.ACTIVE},
    )


def test_cron_parser_and_timezone_computation():
    """Valida parser cron POSIX de 5 campos y cálculo de próxima ejecución con zona horaria."""
    assert validate_cron_expression("*/15  *   * * 1-5") == "*/15 * * * 1-5"
    tz = validate_timezone("America/Santiago")
    assert str(tz) == "America/Santiago"

    base = datetime(2026, 12, 3, 12, 7, tzinfo=UTC)
    nxt = compute_next_run("*/15 * * * *", "UTC", after=base)
    assert nxt == datetime(2026, 12, 3, 12, 15, tzinfo=UTC)

    with pytest.raises(ValueError):
        validate_cron_expression("invalid cron")
    with pytest.raises(ValueError):
        validate_timezone("Mars/Olympus")


@pytest.mark.django_db(transaction=True)
def test_workflow_schedule_crud_and_idempotent_celery_beat_dispatch():
    """Crea schedule por API, despacha una sola vez con idempotencia y respeta RLS."""
    dev = User.objects.create_user(
        email="cron_dev@example.com",
        full_name="Cron Dev",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Cron Org", slug="cron-org")
    Membership.objects.create(organization=org, user=dev, role=OrganizationRole.DEVELOPER)
    wf = _create_active_workflow(org, dev)

    client = _auth_client_for(dev)
    create_res = client.post(
        reverse("workflow-schedules", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {
            "name": "Cada 15 min",
            "cron_expression": "*/15 * * * *",
            "timezone_name": "America/Santiago",
            "trigger_payload": {"source": "cron_test"},
        },
        format="json",
    )
    assert create_res.status_code == status.HTTP_201_CREATED
    sched_id = create_res.json()["schedule"]["id"]

    # Forzar next_run_at vencido para probar dispatch_due_schedules_task
    due_time = timezone.now() - timedelta(minutes=2)
    with tenant_transaction(org.id):
        WorkflowSchedule.objects.filter(id=sched_id).update(next_run_at=due_time)

    dispatched = dispatch_due_schedules_task()
    assert dispatched >= 1

    # Segunda llamada inmediata no debe duplicar ejecución porque next_run_at avanzó
    assert dispatch_due_schedules_task() == 0

    with tenant_transaction(org.id):
        sched = WorkflowSchedule.objects.get(id=sched_id)
        assert sched.last_execution_id is not None
        exec_obj = WorkflowExecution.objects.get(id=sched.last_execution_id)
        assert exec_obj.execution_mode == ExecutionMode.SCHEDULE
        assert exec_obj.trigger_payload == {"source": "cron_test"}


@pytest.mark.django_db(transaction=True)
def test_time_travel_replay_preserves_ancestors_and_overrides_context():
    """Replay desde un nodo preserva nodos ancestros completados sin re-ejecutarlos."""
    op = User.objects.create_user(
        email="replay_op@example.com",
        full_name="Replay Op",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Replay Org", slug="replay-org")
    Membership.objects.create(organization=org, user=op, role=OrganizationRole.OPERATOR)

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
                            "source_path": "trigger.name",
                            "target_key": "clean_name",
                            "operation": "upper",
                        }
                    ]
                },
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {"final_status": "completed"}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "tr1", "label": ""},
            {"id": "e2", "source": "tr1", "target": "end1", "label": ""},
        ],
    }
    wf = _create_active_workflow(org, op, definition=definition)
    client = _auth_client_for(op)

    exec_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"name": "original"}},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED
    orig_id = exec_res.json()["execution"]["id"]

    replay_res = client.post(
        reverse(
            "execution-replay-from-node",
            kwargs={"org_id": org.id, "execution_id": orig_id, "node_id": "tr1"},
        ),
        {"override_context": {"name": "corregido"}},
        format="json",
    )
    assert replay_res.status_code == status.HTTP_201_CREATED
    replay_data = replay_res.json()["execution"]
    assert replay_data["execution_mode"] == ExecutionMode.REPLAY
    assert replay_data["parent_execution_id"] == orig_id
    assert replay_data["resumed_from_node_id"] == "tr1"
    assert replay_data["status"] == ExecutionStatus.COMPLETED

    with tenant_transaction(org.id):
        t1_node = NodeExecution.objects.get(execution_id=replay_data["id"], node_id="t1")
        tr1_node = NodeExecution.objects.get(execution_id=replay_data["id"], node_id="tr1")
        # El ancestro t1 conservó el payload original (no se re-ejecutó)
        assert t1_node.output_json["payload"]["name"] == "original"
        # El nodo tr1 re-ejecutado aplicó el override_context
        assert tr1_node.output_json["transformed"]["clean_name"] == "CORREGIDO"


@pytest.mark.django_db(transaction=True)
def test_dlq_automatic_capture_replay_bulk_and_discard(monkeypatch):
    """Captura fallos en DLQ automáticamente y permite re-inyectar y descartar."""
    op = User.objects.create_user(
        email="dlq_op@example.com",
        full_name="DLQ Op",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="DLQ Org", slug="dlq-org")
    Membership.objects.create(organization=org, user=op, role=OrganizationRole.OPERATOR)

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
                "id": "http1",
                "type": "http_request",
                "label": "API Externa",
                "config": {"method": "GET", "url": "https://api.example.com/data"},
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {"final_status": "completed"}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "http1", "label": ""},
            {"id": "e2", "source": "http1", "target": "end1", "label": ""},
        ],
    }
    wf = _create_active_workflow(org, op, definition=definition)
    client = _auth_client_for(op)

    def _fail_http(*args, **kwargs):
        raise RuntimeError("Timeout remoto simulado")

    monkeypatch.setattr("apps.execution.engine.execute_http_request_node", _fail_http)

    fail_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"order": 42}},
        format="json",
    )
    assert fail_res.status_code == status.HTTP_201_CREATED
    assert fail_res.json()["execution"]["status"] == ExecutionStatus.FAILED

    dlq_list = client.get(reverse("execution-dlq-list", kwargs={"org_id": org.id}))
    assert dlq_list.status_code == status.HTTP_200_OK
    events = dlq_list.json()["events"]
    assert len(events) == 1
    assert events[0]["status"] == DeadLetterStatus.PENDING
    assert "Timeout remoto simulado" in events[0]["error_message"]

    # Restaurar ejecución exitosa para el replay desde DLQ
    monkeypatch.setattr(
        "apps.execution.engine.execute_http_request_node",
        lambda **kwargs: {"status_code": 200, "ok": True},
    )
    replay_dlq = client.post(
        reverse("execution-dlq-replay", kwargs={"org_id": org.id, "event_id": events[0]["id"]}),
        {},
        format="json",
    )
    assert replay_dlq.status_code == status.HTTP_200_OK
    assert replay_dlq.json()["event"]["status"] == DeadLetterStatus.REPLAYED
    assert replay_dlq.json()["execution"]["execution_mode"] == ExecutionMode.DLQ_REPLAY
    assert replay_dlq.json()["execution"]["status"] == ExecutionStatus.COMPLETED

    # Crear otro evento DLQ y probar discard
    with tenant_transaction(org.id):
        extra = DeadLetterEvent.objects.create(
            organization=org,
            workflow=wf,
            error_message="Fallo manual",
            status=DeadLetterStatus.PENDING,
        )
    discard_res = client.post(
        reverse("execution-dlq-discard", kwargs={"org_id": org.id, "event_id": extra.id}),
        {},
        format="json",
    )
    assert discard_res.status_code == status.HTTP_200_OK
    assert discard_res.json()["event"]["status"] == DeadLetterStatus.DISCARDED


@pytest.mark.django_db(transaction=True)
def test_sse_execution_stream_and_cross_tenant_isolation():
    """Verifica streaming SSE con snapshot inicial y aislamiento entre organizaciones."""
    user_a = User.objects.create_user(
        email="sse_a@example.com",
        full_name="User A",
        password="NexoFlow#Secure2026!",
    )
    user_b = User.objects.create_user(
        email="sse_b@example.com",
        full_name="User B",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="SSE Org A", slug="sse-org-a")
    org_b = Organization.objects.create(name="SSE Org B", slug="sse-org-b")
    Membership.objects.create(organization=org_a, user=user_a, role=OrganizationRole.OPERATOR)
    Membership.objects.create(organization=org_b, user=user_b, role=OrganizationRole.OPERATOR)

    wf_a = _create_active_workflow(org_a, user_a)
    client_a = _auth_client_for(user_a)
    exec_res = client_a.post(
        reverse("workflow-execute", kwargs={"org_id": org_a.id, "workflow_id": wf_a.id}),
        {},
        format="json",
    )
    exec_id = exec_res.json()["execution"]["id"]

    stream_res = client_a.get(
        reverse("execution-stream", kwargs={"org_id": org_a.id, "execution_id": exec_id})
    )
    assert stream_res.status_code == status.HTTP_200_OK
    assert "text/event-stream" in stream_res["Content-Type"]
    body = b"".join(stream_res.streaming_content).decode("utf-8")
    assert "event: snapshot" in body
    assert "event: execution.finished" in body

    # Usuario de Org B no puede leer stream de Org A
    client_b = _auth_client_for(user_b)
    forbidden = client_b.get(
        reverse("execution-stream", kwargs={"org_id": org_a.id, "execution_id": exec_id})
    )
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN

    if connection.vendor == "postgresql":
        call_command("verify_rls")
