"""Pruebas integrales de Fase 12: PII Vault, Fallback/Caché IA, Shadow Mode y Aprobaciones HITL."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionMode, ExecutionStatus, WorkflowExecution
from apps.identity.models import User
from apps.intelligence.models import AIProviderConfig, AIProviderType, AIUsageLog, PIIProtectionMode
from apps.intelligence.pii_vault import (
    _LOCAL_VAULT_FALLBACK,
    protect_pii_text,
    rehydrate_and_purge_pii,
)
from apps.intelligence.providers import AIResponse
from apps.intelligence.routing import is_circuit_open
from apps.notifications.models import ApprovalRequest, ApprovalStatus, SignedApprovalToken
from apps.notifications.tasks import check_approval_slas_task
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole
from apps.workflows.models import WorkflowStatus
from apps.workflows.services import create_workflow, create_workflow_version, update_workflow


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


def test_pii_vault_detects_rut_email_card_rehydrates_and_purges():
    """Tokeniza PII con AES-256-GCM, rehidrata salida y purga el mapa inmediatamente."""
    text = "Cliente: 12.345.678-5, correo ana@acme.cl, tarjeta 4532015112830366"
    res = protect_pii_text(text, mode="vault_reversible", organization_id="org-pii-1")
    assert "[RUT_1]" in res.protected_text
    assert "[EMAIL_1]" in res.protected_text
    assert "[CARD_1]" in res.protected_text
    assert "ana@acme.cl" not in res.protected_text
    assert "12.345.678-5" not in res.protected_text
    assert res.vault_id is not None
    assert res.entities_counts == {"email": 1, "rut": 1, "card": 1}

    llm_out = {"contact": "[EMAIL_1]", "doc": "[RUT_1]"}
    restored = rehydrate_and_purge_pii(
        llm_out,
        organization_id="org-pii-1",
        vault_id=res.vault_id,
    )
    assert restored == {"contact": "ana@acme.cl", "doc": "12.345.678-5"}
    # Tras purgar, el mapa no puede volver a rehidratar
    assert f"nexoflow:piivault:org-pii-1:{res.vault_id}" not in _LOCAL_VAULT_FALLBACK


@pytest.mark.django_db(transaction=True)
def test_ai_routing_fallback_circuit_breaker_and_normalized_cache(monkeypatch):
    """Conmuta al proveedor fallback ante fallos y sirve aciertos desde caché normalizada."""
    admin = User.objects.create_user(
        email="ai_route@example.com",
        full_name="AI Route",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="AI Route Org", slug="ai-route-org")
    Membership.objects.create(organization=org, user=admin, role=OrganizationRole.ADMIN)
    client = _auth_client_for(admin)

    with tenant_transaction(org.id):
        p_primary = AIProviderConfig.objects.create(
            organization=org,
            name="Primary Failing",
            provider_type=AIProviderType.OPENAI_COMPATIBLE,
            model_name="gpt-primary",
            endpoint_url="https://api.openai.com/v1/chat/completions",
            is_default=True,
        )
        p_fallback = AIProviderConfig.objects.create(
            organization=org,
            name="Fallback Local",
            provider_type=AIProviderType.LOCAL_DETERMINISTIC,
            model_name="nexoflow-structured-v1",
            is_default=False,
        )

    pol_res = client.post(
        reverse("ai-routing-policy-list-create", kwargs={"org_id": org.id}),
        {
            "name": "Politica Resiliente",
            "primary_provider_id": str(p_primary.id),
            "fallback_provider_ids": [str(p_fallback.id)],
            "pii_protection_mode": PIIProtectionMode.VAULT_REVERSIBLE,
            "enable_cache": True,
        },
        format="json",
    )
    assert pol_res.status_code == status.HTTP_201_CREATED

    def _mock_resolve(cfg):
        if cfg and cfg.id == p_primary.id:

            class _FailProvider:
                provider_type = AIProviderType.OPENAI_COMPATIBLE
                model_name = "gpt-primary"

                def invoke(self, req):
                    raise RuntimeError("429 Rate Limit")

                def estimate_cost_usd(self, i, o):
                    return 0

            return _FailProvider()

        class _OkProvider:
            provider_type = AIProviderType.LOCAL_DETERMINISTIC
            model_name = "nexoflow-structured-v1"

            def invoke(self, req):
                return AIResponse(
                    raw_output={"summary": f"Procesado: {req.untrusted_text}"},
                    input_tokens=40,
                    output_tokens=20,
                    model_name="nexoflow-structured-v1",
                    provider_type=AIProviderType.LOCAL_DETERMINISTIC,
                )

            def estimate_cost_usd(self, i, o):
                return 0

        return _OkProvider()

    monkeypatch.setattr("apps.intelligence.services.resolve_provider", _mock_resolve)

    # 1ra llamada: falla primario -> fallback activado + guarda caché
    r1 = client.post(
        reverse("ai-playground", kwargs={"org_id": org.id}),
        {
            "task_type": "summarize",
            "text": "Enviar reporte a maria@acme.cl",
            "output_schema_name": "SummaryOutput",
        },
        format="json",
    )
    assert r1.status_code == status.HTTP_200_OK
    assert r1.json()["usage"]["fallback_used"] is True
    assert r1.json()["usage"]["cache_hit"] is False
    assert "maria@acme.cl" in r1.json()["structured_result"]["summary"]

    # 2da llamada con espacios distintos: cache_hit=True y costo 0
    r2 = client.post(
        reverse("ai-playground", kwargs={"org_id": org.id}),
        {
            "task_type": "summarize",
            "text": "  Enviar   reporte   a   maria@acme.cl  ",
            "output_schema_name": "SummaryOutput",
        },
        format="json",
    )
    assert r2.status_code == status.HTTP_200_OK
    assert r2.json()["usage"]["cache_hit"] is True
    assert r2.json()["usage"]["total_tokens"] == 0
    assert "maria@acme.cl" in r2.json()["structured_result"]["summary"]
    assert not is_circuit_open(str(p_fallback.id))
    assert AIUsageLog.objects.filter(organization=org, cache_hit=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_shadow_mode_dry_run_report_and_promote(monkeypatch):
    """Shadow Mode ejecuta sin efectos externos, genera diff y permite promover a producción."""
    dev = User.objects.create_user(
        email="shadow_dev@example.com",
        full_name="Shadow Dev",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Shadow Org", slug="shadow-org")
    Membership.objects.create(organization=org, user=dev, role=OrganizationRole.DEVELOPER)
    Membership.objects.filter(organization=org, user=dev).update(role=OrganizationRole.ADMIN)

    wf, v1 = create_workflow(organization=org, actor=dev, name="Flujo Shadow", description="v1")
    v2_def = {
        "variables": [],
        "nodes": [
            {
                "id": "t1",
                "type": "trigger",
                "label": "Inicio",
                "config": {"trigger_mode": "manual"},
            },
            {
                "id": "mail1",
                "type": "send_email",
                "label": "Enviar correo",
                "config": {
                    "to_template": "c@acme.com",
                    "subject_template": "Hola",
                    "body_template": "Test",
                },
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {"final_status": "completed"}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "mail1", "label": ""},
            {"id": "e2", "source": "mail1", "target": "end1", "label": ""},
        ],
    }
    v2, _ = create_workflow_version(
        organization=org,
        workflow=wf,
        actor=dev,
        definition=v2_def,
        changelog="v2 candidata con email",
    )
    # v3 es la versión activa en producción (sin send_email); v2 queda como versión sombra
    v1_def = v1.definition_json
    create_workflow_version(
        organization=org,
        workflow=wf,
        actor=dev,
        definition=v1_def,
        changelog="v3 produccion sin email",
    )
    wf = update_workflow(
        organization=org,
        workflow=wf,
        actor=dev,
        data={"status": WorkflowStatus.ACTIVE},
    )

    client = _auth_client_for(dev)
    cfg_res = client.patch(
        reverse("workflow-shadow-config", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"shadow_version_id": str(v2.id), "shadow_sample_rate": 100},
        format="json",
    )
    assert cfg_res.status_code == status.HTTP_200_OK

    email_calls = 0

    def _spy_email(**kwargs):
        nonlocal email_calls
        email_calls += 1
        return {"sent": True}

    monkeypatch.setattr("apps.execution.engine.execute_send_email_node", _spy_email)

    exec_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"x": 1}},
        format="json",
    )
    assert exec_res.status_code == status.HTTP_201_CREATED
    # Shadow Mode interceptó SEND_EMAIL con dry_run=True (0 envíos reales)
    assert email_calls == 0

    with tenant_transaction(org.id):
        shadow_exec = WorkflowExecution.objects.get(
            organization=org,
            execution_mode=ExecutionMode.SHADOW,
        )
        assert shadow_exec.status == ExecutionStatus.COMPLETED

    rep_res = client.get(
        reverse("workflow-shadow-report", kwargs={"org_id": org.id, "workflow_id": wf.id})
    )
    assert rep_res.status_code == status.HTTP_200_OK
    assert rep_res.json()["summary"]["total_pairs"] == 1

    prom_res = client.post(
        reverse("workflow-shadow-promote", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {},
        format="json",
    )
    assert prom_res.status_code == status.HTTP_200_OK
    assert prom_res.json()["workflow"]["shadow_version_id"] is None
    assert prom_res.json()["version"]["version_number"] == 4


@pytest.mark.django_db(transaction=True)
def test_approval_quorum_signed_link_and_sla_task():
    """Valida quórum N de M, enlace firmado single-use (GET seguro + POST) y tarea SLA."""
    op1 = User.objects.create_user(
        email="quorum_op1@example.com",
        full_name="Op 1",
        password="NexoFlow#Secure2026!",
    )
    op2 = User.objects.create_user(
        email="quorum_op2@example.com",
        full_name="Op 2",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Quorum Org", slug="quorum-org")
    Membership.objects.create(organization=org, user=op1, role=OrganizationRole.OPERATOR)
    Membership.objects.create(organization=org, user=op2, role=OrganizationRole.OPERATOR)

    quorum_def = {
        "variables": [],
        "nodes": [
            {
                "id": "t1",
                "type": "trigger",
                "label": "Inicio",
                "config": {"trigger_mode": "manual"},
            },
            {
                "id": "app1",
                "type": "approval",
                "label": "Aprobación Dual",
                "config": {
                    "approver_role": "operator",
                    "required_approvals": 2,
                    "escalation_role": "owner",
                    "escalate_after_hours": 1,
                    "timeout_hours": 24,
                },
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {"final_status": "completed"}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "app1", "label": ""},
            {"id": "e2", "source": "app1", "target": "end1", "label": ""},
        ],
    }
    wf, _ = create_workflow(organization=org, actor=op1, name="Flujo Quórum", description="Q")
    create_workflow_version(organization=org, workflow=wf, actor=op1, definition=quorum_def)
    wf = update_workflow(
        organization=org,
        workflow=wf,
        actor=op1,
        data={"status": WorkflowStatus.ACTIVE},
    )

    c1 = _auth_client_for(op1)
    c2 = _auth_client_for(op2)
    exec_res = c1.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {},
        format="json",
    )
    exec_id = exec_res.json()["execution"]["id"]
    approval_id = c1.get(reverse("approval-list", kwargs={"org_id": org.id})).json()["approvals"][
        0
    ]["id"]

    # 1er voto (op1): mantiene pending (1/2)
    v1_res = c1.post(
        reverse("approval-decide", kwargs={"org_id": org.id, "approval_id": approval_id}),
        {"decision": "approved", "comment": "Voto 1"},
        format="json",
    )
    assert v1_res.status_code == status.HTTP_200_OK
    assert v1_res.json()["approval"]["status"] == ApprovalStatus.PENDING

    # Doble voto del mismo usuario debe rechazarse
    dup_res = c1.post(
        reverse("approval-decide", kwargs={"org_id": org.id, "approval_id": approval_id}),
        {"decision": "approved"},
        format="json",
    )
    assert dup_res.status_code == status.HTTP_400_BAD_REQUEST

    # Escalamiento SLA simulando antigüedad > 1h
    with tenant_transaction(org.id):
        ApprovalRequest.objects.filter(id=approval_id).update(
            created_at=timezone.now() - timedelta(hours=2)
        )
    sla_res = check_approval_slas_task()
    assert sla_res["escalated"] >= 1

    # 2do voto (op2) mediante enlace firmado HMAC (GET no consume, POST sí consume y reanuda DAG)
    link_res = c2.post(
        reverse("approval-signed-link", kwargs={"org_id": org.id, "approval_id": approval_id}),
        {},
        format="json",
    )
    assert link_res.status_code == status.HTTP_201_CREATED
    raw_token = link_res.json()["token"]

    pub_client = APIClient()
    pub_url = reverse("approval-signed-public", kwargs={"org_id": org.id})
    get_res = pub_client.get(f"{pub_url}?token={raw_token}")
    assert get_res.status_code == status.HTTP_200_OK
    assert SignedApprovalToken.objects.filter(
        approval_id=approval_id, used_at__isnull=True
    ).exists()

    post_res = pub_client.post(
        pub_url,
        {"token": raw_token, "decision": "approved", "comment": "Voto 2 firmado"},
        format="json",
    )
    assert post_res.status_code == status.HTTP_200_OK
    assert post_res.json()["approval"]["status"] == ApprovalStatus.APPROVED

    # Reutilizar token debe fallar
    reuse_res = pub_client.post(
        pub_url,
        {"token": raw_token, "decision": "approved"},
        format="json",
    )
    assert reuse_res.status_code == status.HTTP_400_BAD_REQUEST

    with tenant_transaction(org.id):
        assert WorkflowExecution.objects.get(id=exec_id).status == ExecutionStatus.COMPLETED

    if connection.vendor == "postgresql":
        call_command("verify_rls")
