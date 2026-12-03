"""Pruebas de Integrations: SSRF, AES-256-GCM, rotación, webhooks HMAC, nodos y RLS."""

import base64
import json
import secrets
import socket

import pytest
from django.core import mail
from django.db import connection, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus
from apps.identity.models import User
from apps.integrations.hmac_auth import (
    HEADER_DELIVERY,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    sign_webhook_payload,
)
from apps.integrations.models import (
    Integration,
    IntegrationType,
    WebhookDeliveryLog,
    WebhookDirection,
    WebhookEndpoint,
)
from apps.integrations.services import create_integration
from apps.integrations.ssrf import (
    OutboundHttpResponse,
    SSRFBlockedError,
    safe_https_request,
    validate_outbound_url,
)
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


def test_ssrf_blocks_private_loopback_metadata_cgnat_and_redirects():
    """Bloquea HTTP plano, IPs internas, DNS privado, puertos inválidos y redirecciones SSRF."""
    blocked_urls = [
        "http://api.example.com/v1",
        "https://localhost/secret",
        "https://127.0.0.1/admin",
        "https://10.0.0.1/internal",
        "https://169.254.169.254/latest/meta-data/",
        "https://100.64.0.5/cgnat",
        "https://[::1]/loopback",
        "https://[::ffff:169.254.169.254]/mapped",
        "https://api.example.com:8443/custom-port",
        "https://user:pass@api.example.com/creds",
    ]
    for url in blocked_urls:
        with pytest.raises(SSRFBlockedError):
            validate_outbound_url(url)

    def _private_dns(hostname, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.50", port))]

    with pytest.raises(SSRFBlockedError):
        validate_outbound_url("https://rebind.example.com/hook", resolver=_private_dns)

    class _FakeResp:
        def __init__(self, code: int, headers: dict[str, str], body: bytes):
            self.status = code
            self._headers = headers
            self._body = body

        def read(self, n: int = -1) -> bytes:
            return self._body[:n]

        def getheaders(self):
            return list(self._headers.items())

    class _RedirectToMetadataConn:
        def __init__(self, **kwargs):
            pass

        def request(self, method, path, body=None, headers=None):
            pass

        def getresponse(self):
            return _FakeResp(302, {"Location": "https://169.254.169.254/latest/meta-data/"}, b"")

        def close(self):
            pass

    def _public_dns(hostname, port, type=0):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    with pytest.raises(SSRFBlockedError):
        safe_https_request(
            method="GET",
            url="https://example.com/start",
            resolver=_public_dns,
            connection_factory=_RedirectToMetadataConn,
        )


@pytest.mark.django_db
def test_integration_crud_aes_encryption_and_key_rotation(monkeypatch):
    """Cifra secretos con AES-256-GCM, nunca los expone en texto plano y soporta rotación."""
    k1 = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    k2 = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    monkeypatch.setenv("NEXOFLOW_ACTIVE_KEY_ID", "v1")
    monkeypatch.setenv("NEXOFLOW_ENCRYPTION_KEYS_JSON", json.dumps({"v1": k1}))

    dev = User.objects.create_user(
        email="integ_dev@example.com",
        full_name="Dev User",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Integ Org", slug="integ-org")
    Membership.objects.create(organization=org, user=dev, role=OrganizationRole.DEVELOPER)

    client = _auth_client_for(dev)
    res = client.post(
        reverse("integration-list-create", kwargs={"org_id": org.id}),
        {
            "name": "CRM Externo",
            "integration_type": IntegrationType.REST_API,
            "config_json": {"base_url": "https://api.example.com/v1"},
            "secrets": {"bearer_token": "super-secret-crm-token"},
        },
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    integ_data = res.json()["integration"]
    assert integ_data["secret_keys"] == ["bearer_token"]
    assert integ_data["secret_key_version"] == "v1"
    assert "super-secret-crm-token" not in json.dumps(integ_data)

    db_obj = Integration.objects.get(id=integ_data["id"])
    assert "super-secret-crm-token" not in json.dumps(db_obj.encrypted_secrets)

    # Rotar anillo hacia v2 manteniendo v1 para descifrar
    monkeypatch.setenv("NEXOFLOW_ACTIVE_KEY_ID", "v2")
    monkeypatch.setenv("NEXOFLOW_ENCRYPTION_KEYS_JSON", json.dumps({"v1": k1, "v2": k2}))

    rot_res = client.post(
        reverse(
            "integration-rotate-secrets", kwargs={"org_id": org.id, "integration_id": db_obj.id}
        ),
        {},
        format="json",
    )
    assert rot_res.status_code == status.HTTP_200_OK
    assert rot_res.json()["integration"]["secret_key_version"] == "v2"


@pytest.mark.django_db(transaction=True)
def test_inbound_webhook_hmac_execution_invalid_signature_and_replay():
    """Valida HMAC-SHA256 en webhook entrante, ejecución, firma inválida y replay."""
    dev = User.objects.create_user(
        email="wh_dev@example.com",
        full_name="WH Dev",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="WH Org", slug="wh-org")
    Membership.objects.create(organization=org, user=dev, role=OrganizationRole.DEVELOPER)
    wf, _ = create_workflow(organization=org, actor=dev, name="Webhook Flow")

    client = _auth_client_for(dev)
    wh_res = client.post(
        reverse("webhook-endpoint-list-create", kwargs={"org_id": org.id}),
        {"name": "Hook Eventos", "workflow_id": str(wf.id), "replay_window_seconds": 300},
        format="json",
    )
    assert wh_res.status_code == status.HTTP_201_CREATED
    signing_secret = wh_res.json()["signing_secret"]
    public_token = wh_res.json()["webhook_endpoint"]["public_token"]
    assert signing_secret.startswith("whsec_")

    ingest_url = reverse("webhook-ingest", kwargs={"org_id": org.id, "public_token": public_token})
    raw_body = json.dumps({"order_id": "ORD-77", "amount": 150}).encode("utf-8")
    headers = sign_webhook_payload(secret=signing_secret, raw_body=raw_body, delivery_id="dlv-100")

    anon_client = APIClient()
    ok_res = anon_client.post(
        ingest_url,
        data=raw_body,
        content_type="application/json",
        HTTP_X_NEXOFLOW_TIMESTAMP=headers[HEADER_TIMESTAMP],
        HTTP_X_NEXOFLOW_DELIVERY=headers[HEADER_DELIVERY],
        HTTP_X_NEXOFLOW_SIGNATURE=headers[HEADER_SIGNATURE],
    )
    assert ok_res.status_code == status.HTTP_202_ACCEPTED
    assert ok_res.json()["accepted"] is True
    assert ok_res.json()["execution_status"] == ExecutionStatus.COMPLETED

    # Replay con mismo delivery_id -> 409 Conflict
    replay_res = anon_client.post(
        ingest_url,
        data=raw_body,
        content_type="application/json",
        HTTP_X_NEXOFLOW_TIMESTAMP=headers[HEADER_TIMESTAMP],
        HTTP_X_NEXOFLOW_DELIVERY=headers[HEADER_DELIVERY],
        HTTP_X_NEXOFLOW_SIGNATURE=headers[HEADER_SIGNATURE],
    )
    assert replay_res.status_code == status.HTTP_409_CONFLICT

    # Firma inválida -> 401
    bad_res = anon_client.post(
        ingest_url,
        data=raw_body,
        content_type="application/json",
        HTTP_X_NEXOFLOW_TIMESTAMP=headers[HEADER_TIMESTAMP],
        HTTP_X_NEXOFLOW_DELIVERY="dlv-101",
        HTTP_X_NEXOFLOW_SIGNATURE="v1=0000000000000000",
    )
    assert bad_res.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db(transaction=True)
def test_execution_http_webhook_email_and_ssrf_failure(monkeypatch):
    """Ejecuta nodos HTTP Request, Webhook y Send Email en DAG y falla ante intento SSRF."""
    op = User.objects.create_user(
        email="exec_integ@example.com",
        full_name="Op Integ",
        password="NexoFlow#Secure2026!",
    )
    org = Organization.objects.create(name="Nodes Org", slug="nodes-org")
    Membership.objects.create(organization=org, user=op, role=OrganizationRole.OPERATOR)

    rest_integ = create_integration(
        organization=org,
        actor=op,
        name="API Pagos",
        integration_type=IntegrationType.REST_API,
        config_json={"base_url": "https://payments.example.com"},
        secrets_map={"bearer_token": "tok-live-999"},
    )

    captured_requests: list[dict] = []

    def _mock_safe_https_request(
        *, method, url, headers=None, body=None, timeout_seconds=15, **kwargs
    ):
        captured_requests.append({"method": method, "url": url, "headers": headers or {}})
        return OutboundHttpResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            body_text='{"ok": true}',
            json_body={"ok": True},
            final_url=url,
        )

    monkeypatch.setattr("apps.integrations.connectors.safe_https_request", _mock_safe_https_request)

    wf_def = {
        "variables": [],
        "nodes": [
            {"id": "t1", "type": "trigger", "label": "Inicio", "config": {}},
            {
                "id": "http1",
                "type": "http_request",
                "label": "Consultar API",
                "config": {
                    "method": "GET",
                    "url": "https://payments.example.com/status",
                    "integration_id": str(rest_integ.id),
                },
            },
            {
                "id": "wh1",
                "type": "webhook",
                "label": "Notificar Hook",
                "config": {
                    "target_url": "https://hooks.example.com/done",
                    "include_signature": True,
                },
            },
            {
                "id": "mail1",
                "type": "send_email",
                "label": "Enviar Correo",
                "config": {
                    "to_template": "{{trigger.email}}",
                    "subject_template": "Orden {{trigger.order_id}}",
                    "body_template": "Procesada correctamente.",
                },
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "http1"},
            {"id": "e2", "source": "http1", "target": "wh1"},
            {"id": "e3", "source": "wh1", "target": "mail1"},
            {"id": "e4", "source": "mail1", "target": "end1"},
        ],
    }

    wf, _ = create_workflow(organization=org, actor=op, name="Conectores Reales", definition=wf_def)
    client = _auth_client_for(op)
    mail.outbox.clear()

    res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf.id}),
        {"trigger_payload": {"email": "cliente@acme.com", "order_id": "A-42"}},
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    assert res.json()["execution"]["status"] == ExecutionStatus.COMPLETED
    assert len(captured_requests) == 2
    assert captured_requests[0]["headers"]["Authorization"] == "Bearer tok-live-999"
    assert HEADER_SIGNATURE in captured_requests[1]["headers"]
    assert len(mail.outbox) == 1
    assert mail.outbox[0].subject == "Orden A-42"

    # Ahora probar SSRF real sin mock: debe fallar la ejecución y el NodeExecution
    monkeypatch.undo()
    ssrf_def = {
        "variables": [],
        "nodes": [
            {"id": "t1", "type": "trigger", "label": "Inicio", "config": {}},
            {
                "id": "http_ssrf",
                "type": "http_request",
                "label": "Metadata",
                "config": {"method": "GET", "url": "https://169.254.169.254/latest/meta-data/"},
            },
            {"id": "end1", "type": "end", "label": "Fin", "config": {}},
        ],
        "edges": [
            {"id": "e1", "source": "t1", "target": "http_ssrf"},
            {"id": "e2", "source": "http_ssrf", "target": "end1"},
        ],
    }
    wf_ssrf, _ = create_workflow(organization=org, actor=op, name="SSRF Fail", definition=ssrf_def)
    fail_res = client.post(
        reverse("workflow-execute", kwargs={"org_id": org.id, "workflow_id": wf_ssrf.id}),
        {},
        format="json",
    )
    assert fail_res.status_code == status.HTTP_201_CREATED
    assert fail_res.json()["execution"]["status"] == ExecutionStatus.FAILED
    node_statuses = {
        ne["node_id"]: ne["status"] for ne in fail_res.json()["execution"]["node_executions"]
    }
    assert node_statuses["http_ssrf"] == ExecutionStatus.FAILED


@pytest.mark.django_db
def test_integrations_rbac_and_cross_tenant_isolation():
    """Viewer/Operator no gestionan integraciones; Org B no accede a conectores de Org A."""
    viewer = User.objects.create_user(
        email="integ_viewer@example.com",
        full_name="Viewer",
        password="NexoFlow#Secure2026!",
    )
    operator = User.objects.create_user(
        email="integ_op@example.com",
        full_name="Operator",
        password="NexoFlow#Secure2026!",
    )
    outsider = User.objects.create_user(
        email="integ_outsider@example.com",
        full_name="Outsider",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="Integ A", slug="integ-a")
    org_b = Organization.objects.create(name="Integ B", slug="integ-b")
    Membership.objects.create(organization=org_a, user=viewer, role=OrganizationRole.VIEWER)
    Membership.objects.create(organization=org_a, user=operator, role=OrganizationRole.OPERATOR)
    Membership.objects.create(organization=org_b, user=outsider, role=OrganizationRole.OWNER)

    for restricted_user in (viewer, operator):
        c = _auth_client_for(restricted_user)
        assert (
            c.post(
                reverse("integration-list-create", kwargs={"org_id": org_a.id}),
                {"name": "Blocked", "integration_type": IntegrationType.REST_API},
                format="json",
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )

    outsider_client = _auth_client_for(outsider)
    assert (
        outsider_client.get(
            reverse("integration-list-create", kwargs={"org_id": org_a.id})
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_integration_tables():
    """Verifica aislamiento RLS real en PostgreSQL para las 3 tablas de integrations."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    org_a = Organization.objects.create(name="RLS Integ A", slug="rls-integ-a")
    org_b = Organization.objects.create(name="RLS Integ B", slug="rls-integ-b")
    user = User.objects.create_user(
        email="rls_integ@example.com",
        full_name="RLS Integ",
        password="NexoFlow#Secure2026!",
    )
    integ_a = create_integration(
        organization=org_a,
        actor=user,
        name="Conector A",
        integration_type=IntegrationType.REST_API,
    )
    create_integration(
        organization=org_b,
        actor=user,
        name="Conector B",
        integration_type=IntegrationType.REST_API,
    )
    wf_a, _ = create_workflow(organization=org_a, actor=user, name="WF A")
    with tenant_transaction(org_a.id):
        wh_a = WebhookEndpoint.objects.create(
            organization=org_a,
            name="WH A",
            workflow=wf_a,
            public_token="tok-rls-a",
            encrypted_signing_secret={"v1": "enc"},
        )
        WebhookDeliveryLog.objects.create(
            organization=org_a,
            direction=WebhookDirection.INBOUND,
            webhook_endpoint=wh_a,
            delivery_id="dlv-rls-a",
            succeeded=True,
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_integ_rls_role'
                ) THEN
                    CREATE ROLE nexoflow_integ_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_integ_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON integrations_integration,
                   integrations_webhookendpoint,
                   integrations_webhookdeliverylog
                TO nexoflow_integ_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_integ_rls_role;")
            cursor.execute("SELECT name FROM integrations_integration;")
            assert cursor.fetchall() == []
            cursor.execute("SELECT delivery_id FROM integrations_webhookdeliverylog;")
            assert cursor.fetchall() == []

        with tenant_transaction(org_a.id), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_integ_rls_role;")
            cursor.execute("SELECT name FROM integrations_integration;")
            assert [row[0] for row in cursor.fetchall()] == [integ_a.name]
            cursor.execute("SELECT public_token FROM integrations_webhookendpoint;")
            assert [row[0] for row in cursor.fetchall()] == ["tok-rls-a"]
            cursor.execute("SELECT delivery_id FROM integrations_webhookdeliverylog;")
            assert [row[0] for row in cursor.fetchall()] == ["dlv-rls-a"]
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES
                    ON integrations_integration,
                       integrations_webhookendpoint,
                       integrations_webhookdeliverylog
                    FROM nexoflow_integ_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_integ_rls_role;
                DROP ROLE IF EXISTS nexoflow_integ_rls_role;
                """
            )
