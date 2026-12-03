"""Pruebas integrales de la Fase 13: Seguridad Enterprise, Zero-Trust y Cumplimiento."""

import base64
import hashlib
import json
import struct
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient

from apps.audit.models import AuditLog, SIEMExportConfig
from apps.audit.services import record_audit_event, verify_audit_chain
from apps.core.crypto import VaultTransitKeyProvider
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus, NodeExecution, WorkflowExecution
from apps.identity.mfa import generate_totp_code, issue_webauthn_challenge
from apps.identity.models import SSOProviderConfig, User
from apps.identity.sso import complete_oidc_callback
from apps.integrations.models import OrganizationEgressRule
from apps.integrations.ssrf import EgressBlockedError, OutboundHttpResponse, safe_https_request
from apps.notifications.models import ApprovalRequest
from apps.organizations.kms import (
    crypto_shred_organization,
    decrypt_with_org_dek,
    encrypt_with_org_dek,
    rotate_org_dek,
)
from apps.organizations.models import OrganizationAPIKey, OrganizationKeyEnvelope
from apps.organizations.services import create_organization
from apps.workflows.models import Workflow, WorkflowVersion


def _auth_client(email: str, password: str | None = None) -> tuple[APIClient, User]:
    resolved_pass = password or "SuperSecurePass123!"
    user = User.objects.create_user(
        email=email,
        password=resolved_pass,
        full_name="Enterprise Tester",
        is_email_verified=True,
    )
    client = APIClient()
    res = client.post(
        "/api/v1/auth/login/",
        {"email": email, "password": resolved_pass},
        format="json",
    )
    assert res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['access_token']}")
    return client, user


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


@pytest.mark.django_db
def test_mfa_totp_webauthn_step_up_and_approval_enforcement():
    """Valida TOTP, login 2FA, WebAuthn P-256 anti-replay y Step-Up 403 -> unlock."""
    client, user = _auth_client("mfa.owner@acme.cl")
    org, _ = create_organization(actor=user, name="Acme MFA")

    # 1. Enrolar y confirmar TOTP
    enroll_res = client.post("/api/v1/auth/mfa/totp/enroll/", {"name": "Phone TOTP"}, format="json")
    assert enroll_res.status_code == 201
    secret = enroll_res.data["secret"]
    device_id = enroll_res.data["device_id"]

    code = generate_totp_code(secret)
    confirm_res = client.post(
        "/api/v1/auth/mfa/totp/confirm/",
        {"device_id": device_id, "code": code},
        format="json",
    )
    assert confirm_res.status_code == 200
    assert len(confirm_res.data["recovery_codes"]) == 8
    recovery_code = confirm_res.data["recovery_codes"][0]

    # 2. Login ahora exige fase 2 (mfa_required=True)
    login_client = APIClient()
    phase1 = login_client.post(
        "/api/v1/auth/login/",
        {"email": "mfa.owner@acme.cl", "password": "SuperSecurePass123!"},
        format="json",
    )
    assert phase1.status_code == 200
    assert phase1.data["mfa_required"] is True
    challenge_token = phase1.data["mfa_challenge_token"]

    # Completar con recovery code
    phase2 = login_client.post(
        "/api/v1/auth/mfa/verify/",
        {"mfa_challenge_token": challenge_token, "recovery_code": recovery_code},
        format="json",
    )
    assert phase2.status_code == 200
    assert phase2.data["access_token"]

    # 3. Registrar Passkey WebAuthn ECDSA P-256 y verificar assertion con sign_count
    reg_opts = client.post("/api/v1/auth/mfa/webauthn/register/options/", {}, format="json")
    assert reg_opts.status_code == 200
    priv_key = ec.generate_private_key(ec.SECP256R1())
    pub_pem = (
        priv_key.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode("utf-8")
    )
    reg_verify = client.post(
        "/api/v1/auth/mfa/webauthn/register/verify/",
        {
            "name": "YubiKey Demo",
            "challenge": reg_opts.data["challenge"],
            "credential_id": "cred-demo-1",
            "public_key_pem": pub_pem,
            "sign_count": 1,
        },
        format="json",
    )
    assert reg_verify.status_code == 201

    auth_challenge = issue_webauthn_challenge(user_id=str(user.id), purpose="auth")
    client_data_bytes = json.dumps(
        {"type": "webauthn.get", "challenge": auth_challenge, "origin": "http://localhost:5173"}
    ).encode("utf-8")
    # rpIdHash (32 bytes) + flags (UP=0x01) + signCount (big-endian 2)
    auth_data = (b"\x00" * 32) + bytes([0x01]) + struct.pack(">I", 2)
    sig = priv_key.sign(
        auth_data + hashlib.sha256(client_data_bytes).digest(),
        ec.ECDSA(hashes.SHA256()),
    )

    # 4. La sesión sin mfa_verified_at debe recibir 403 step_up_required en acción crítica
    api_key_blocked = client.post(
        f"/api/v1/organizations/{org.id}/security/api-keys/",
        {"name": "Key1", "scopes": ["workflows:read"]},
        format="json",
    )
    assert api_key_blocked.status_code == 403
    assert api_key_blocked.data["code"] == "step_up_required"

    # Aprobación con require_step_up=True también exige step-up
    with tenant_transaction(org.id):
        wf = Workflow.objects.create(
            organization=org, name="WF StepUp", slug="wf-stepup", created_by=user
        )
        ver = WorkflowVersion.objects.create(
            organization=org,
            workflow=wf,
            version_number=1,
            definition_json={"nodes": [], "edges": []},
            is_valid=True,
        )
        exe = WorkflowExecution.objects.create(
            organization=org,
            workflow=wf,
            workflow_version=ver,
            status=ExecutionStatus.WAITING_APPROVAL,
        )
        node_exec = NodeExecution.objects.create(
            organization=org,
            execution=exe,
            node_id="n_appr",
            node_type="approval",
            node_label="Pago crítico",
            idempotency_key=f"{exe.id}:n_appr",
            status=ExecutionStatus.WAITING_APPROVAL,
        )
        appr = ApprovalRequest.objects.create(
            organization=org,
            execution=exe,
            node_execution=node_exec,
            workflow_name=wf.name,
            node_id="n_appr",
            instructions="Pago crítico",
            expires_at=timezone.now() + timedelta(hours=24),
            require_step_up=True,
        )

    appr_blocked = client.post(
        f"/api/v1/organizations/{org.id}/notifications/approvals/{appr.id}/decide/",
        {"decision": "approved"},
        format="json",
    )
    assert appr_blocked.status_code == 403
    assert appr_blocked.data["code"] == "step_up_required"

    # 5. Elevar sesión con Step-Up usando la Passkey WebAuthn
    step_up_res = client.post(
        "/api/v1/auth/mfa/step-up/",
        {
            "webauthn_assertion": {
                "credential_id": "cred-demo-1",
                "client_data_json": _b64u(client_data_bytes),
                "authenticator_data": _b64u(auth_data),
                "signature": _b64u(sig),
            }
        },
        format="json",
    )
    assert step_up_res.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {step_up_res.data['access_token']}")

    # Ahora sí permite crear API Key
    api_key_ok = client.post(
        f"/api/v1/organizations/{org.id}/security/api-keys/",
        {"name": "Key1", "scopes": ["workflows:read"]},
        format="json",
    )
    assert api_key_ok.status_code == 201


@pytest.mark.django_db
def test_sso_oidc_pkce_jwks_and_jit_provisioning():
    """Valida flujo OIDC PKCE S256, verificación JWKS RS256, dominios y JIT provisioning."""
    client, owner = _auth_client("sso.owner@acme.cl")
    org, _ = create_organization(actor=owner, name="Acme SSO")

    sso_res = client.post(
        f"/api/v1/organizations/{org.id}/security/sso/",
        {
            "name": "Okta Demo",
            "issuer_url": "https://idp.acme.example",
            "client_id": "nexoflow-client",
            "allowed_domains": ["acme.example"],
            "group_role_mapping_json": {"sec-admins": "admin"},
            "default_role": "viewer",
            "jit_provisioning": True,
        },
        format="json",
    )
    assert sso_res.status_code == 201

    start_res = APIClient().post(
        "/api/v1/auth/sso/oidc/start/",
        {"organization_slug": org.slug, "redirect_uri": "https://app.nexoflow.cl/login"},
        format="json",
    )
    assert start_res.status_code == 200
    state = start_res.data["state"]
    assert "code_challenge_method=S256" in start_res.data["authorization_url"]

    qs = parse_qs(urlparse(start_res.data["authorization_url"]).query)
    nonce = qs["nonce"][0]

    rsa_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk_dict = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(rsa_priv.public_key()))
    jwk_dict["kid"] = "test-kid-1"
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "RS256"

    id_token = jwt.encode(
        {
            "iss": "https://idp.acme.example",
            "aud": "nexoflow-client",
            "sub": "okta-user-99",
            "email": "jit.admin@acme.example",
            "email_verified": True,
            "name": "JIT Admin",
            "nonce": nonce,
            "groups": ["sec-admins"],
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        },
        rsa_priv,
        algorithm="RS256",
        headers={"kid": "test-kid-1"},
    )

    user, _session, access_token, _refresh, resolved_org = complete_oidc_callback(
        state=state,
        code="auth-code-123",
        http_get_json=lambda _url: {"keys": [jwk_dict]},
        http_post_form=lambda _url, _body: {"id_token": id_token},
    )
    assert resolved_org.id == org.id
    assert user.email == "jit.admin@acme.example"
    assert access_token
    assert org.organizations_membership_set.filter(user=user, role="admin").exists()

    # Reutilizar el mismo state (replay) debe fallar
    with pytest.raises(AuthenticationFailed):
        complete_oidc_callback(
            state=state,
            code="auth-code-123",
            http_get_json=lambda _url: {"keys": [jwk_dict]},
            http_post_form=lambda _url, _body: {"id_token": id_token},
        )


@pytest.mark.django_db
def test_envelope_encryption_vault_mock_rotation_and_crypto_shredding():
    """Valida Envelope Encryption con Env y Vault Transit mock, rotación y crypto-shredding."""
    _, user = _auth_client("kms.owner@acme.cl")
    org, _ = create_organization(actor=user, name="Acme KMS")

    p1 = encrypt_with_org_dek(org, "secreto-v1", record_id="rec1", field_name="api_key")
    assert p1.key_id == "dek:v1"
    assert decrypt_with_org_dek(org, p1, record_id="rec1", field_name="api_key") == "secreto-v1"

    env_v2 = rotate_org_dek(org, actor=user)
    assert env_v2.key_version == 2
    assert decrypt_with_org_dek(org, p1, record_id="rec1", field_name="api_key") == "secreto-v1"

    p2 = encrypt_with_org_dek(org, "secreto-v2", record_id="rec2", field_name="api_key")
    assert p2.key_id == "dek:v2"
    assert decrypt_with_org_dek(org, p2, record_id="rec2", field_name="api_key") == "secreto-v2"

    vault_store: dict[str, tuple[str, str]] = {}

    def fake_vault_transport(url: str, body: dict) -> dict:
        if "/encrypt/" in url:
            token = f"vault:v1:mock-{len(vault_store) + 1}"
            vault_store[token] = (body["plaintext"], body["context"])
            return {"data": {"ciphertext": token}}
        if "/decrypt/" in url:
            pt, ctx = vault_store[body["ciphertext"]]
            assert ctx == body["context"]
            return {"data": {"plaintext": pt}}
        raise AssertionError(f"URL inesperada: {url}")

    vault_provider = VaultTransitKeyProvider(
        vault_addr="https://vault.local:8200",
        vault_token="s.mocktoken",
        http_transport=fake_vault_transport,
    )
    env_v3 = rotate_org_dek(org, actor=user, provider=vault_provider)
    assert env_v3.kms_provider == "vault"
    p3 = encrypt_with_org_dek(
        org, "secreto-vault", record_id="rec3", field_name="token", provider=vault_provider
    )
    assert (
        decrypt_with_org_dek(org, p3, record_id="rec3", field_name="token", provider=vault_provider)
        == "secreto-vault"
    )

    revoked = crypto_shred_organization(org, actor=user)
    assert revoked == 3
    with pytest.raises(ValueError, match="crypto-shredded"):
        decrypt_with_org_dek(org, p1, record_id="rec1", field_name="api_key")


@pytest.mark.django_db(transaction=True)
def test_tamper_evident_audit_chain_and_append_only_trigger():
    """Valida cadena hash AuditLog, endpoint verify y trigger append-only PostgreSQL."""
    client, user = _auth_client("audit.owner@acme.cl")
    org, _ = create_organization(actor=user, name="Acme Audit")

    e1 = record_audit_event("custom.event.one", organization=org, actor=user)
    e2 = record_audit_event("custom.event.two", organization=org, actor=user)
    assert e2.sequence_number == e1.sequence_number + 1
    assert e2.prev_hash == e1.entry_hash

    verify_res = client.get(f"/api/v1/organizations/{org.id}/audit/verify/")
    assert verify_res.status_code == 200
    assert verify_res.data["verification"]["is_valid"] is True
    assert verify_res.data["verification"]["verified_entries"] >= 3

    # Trigger PostgreSQL debe impedir UPDATE o DELETE directo sobre audit_auditlog
    with (
        pytest.raises(DatabaseError, match="append-only"),
        tenant_transaction(org.id),
        connection.cursor() as cursor,
    ):
        cursor.execute("UPDATE audit_auditlog SET action = 'tampered' WHERE id = %s;", [str(e1.id)])

    with (
        pytest.raises(DatabaseError, match="append-only"),
        tenant_transaction(org.id),
        connection.cursor() as cursor,
    ):
        cursor.execute("DELETE FROM audit_auditlog WHERE id = %s;", [str(e1.id)])

    # Incluso desactivando el trigger temporalmente en prueba, verify_audit_chain detecta corrupción
    with tenant_transaction(org.id), connection.cursor() as cursor:
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER trg_audit_auditlog_append_only;")
        cursor.execute(
            "UPDATE audit_auditlog SET action = 'tampered.action' WHERE id = %s;",
            [str(e2.id)],
        )
        cursor.execute("ALTER TABLE audit_auditlog ENABLE TRIGGER trg_audit_auditlog_append_only;")

    corrupted = verify_audit_chain(org.id)
    assert corrupted["is_valid"] is False
    assert corrupted["first_broken_id"] == str(e2.id)


@pytest.mark.django_db
def test_scoped_api_key_authentication_and_cross_tenant_isolation():
    """Valida API Keys con scopes mínimos, workflow_id permitido y aislamiento multi-tenant."""
    client, owner = _auth_client("apikey.owner@acme.cl")
    org_a, _ = create_organization(actor=owner, name="Org Key A")
    org_b, _ = create_organization(actor=owner, name="Org Key B")

    with tenant_transaction(org_a.id):
        wf_allowed = Workflow.objects.create(
            organization=org_a, name="Allowed WF", slug="allowed-wf", created_by=owner
        )
        wf_other = Workflow.objects.create(
            organization=org_a, name="Other WF", slug="other-wf", created_by=owner
        )

    create_res = client.post(
        f"/api/v1/organizations/{org_a.id}/security/api-keys/",
        {
            "name": "Runner Key",
            "scopes": ["workflows:read"],
            "allowed_workflow_ids": [str(wf_allowed.id)],
        },
        format="json",
    )
    assert create_res.status_code == 201
    raw_key = create_res.data["raw_key"]
    key_id = create_res.data["api_key"]["id"]

    api_client = APIClient()
    api_client.credentials(HTTP_AUTHORIZATION=f"ApiKey {raw_key}")

    ok_res = api_client.get(f"/api/v1/organizations/{org_a.id}/workflows/{wf_allowed.id}/")
    assert ok_res.status_code == 200

    wf_denied = api_client.get(f"/api/v1/organizations/{org_a.id}/workflows/{wf_other.id}/")
    assert wf_denied.status_code == 403

    scope_denied = api_client.post(
        f"/api/v1/organizations/{org_a.id}/workflows/",
        {"name": "New WF"},
        format="json",
    )
    assert scope_denied.status_code == 403

    cross_tenant = api_client.get(f"/api/v1/organizations/{org_b.id}/workflows/")
    assert cross_tenant.status_code == 401

    del_res = client.delete(f"/api/v1/organizations/{org_a.id}/security/api-keys/{key_id}/")
    assert del_res.status_code == 204
    revoked_res = api_client.get(f"/api/v1/organizations/{org_a.id}/workflows/{wf_allowed.id}/")
    assert revoked_res.status_code == 401


@pytest.mark.django_db
def test_egress_firewall_opt_in_and_redirect_enforcement():
    """Valida Egress Firewall opt-in incluyendo validación de redirecciones HTTP 302."""
    client, owner = _auth_client("egress.owner@acme.cl")
    org, _ = create_organization(actor=owner, name="Acme Egress")

    policy_res = client.patch(
        f"/api/v1/organizations/{org.id}/security/egress/policy/",
        {"egress_allowlist_enabled": True},
        format="json",
    )
    assert policy_res.status_code == 200

    rule_res = client.post(
        f"/api/v1/organizations/{org.id}/security/egress/",
        {"domain_pattern": "*.allowed.example", "allowed_ports": [443]},
        format="json",
    )
    assert rule_res.status_code == 201

    class FakeConn:
        def __init__(self, *, resolved_ip, hostname, port, timeout):
            self.hostname = hostname

        def request(self, method, path, body=None, headers=None):
            pass

        def getresponse(self):
            class Resp:
                def __init__(self, host):
                    if host == "redir.allowed.example":
                        self.status = 302
                        self._headers = [("Location", "https://evil.unapproved.example/leak")]
                        self._body = b""
                    else:
                        self.status = 200
                        self._headers = []
                        self._body = b'{"ok": true}'

                def getheaders(self):
                    return self._headers

                def read(self, _n):
                    return self._body

            return Resp(self.hostname)

        def close(self):
            pass

    def fake_dns(host, port, type=None):
        return [(None, None, None, None, ("93.184.216.34", port))]

    ok_resp = safe_https_request(
        method="GET",
        url="https://api.allowed.example/v1/ping",
        resolver=fake_dns,
        connection_factory=FakeConn,
        organization_id=str(org.id),
    )
    assert isinstance(ok_resp, OutboundHttpResponse)
    assert ok_resp.status_code == 200

    with pytest.raises(EgressBlockedError):
        safe_https_request(
            method="GET",
            url="https://blocked.example/data",
            resolver=fake_dns,
            connection_factory=FakeConn,
            organization_id=str(org.id),
        )

    with pytest.raises(EgressBlockedError):
        safe_https_request(
            method="GET",
            url="https://redir.allowed.example/start",
            resolver=fake_dns,
            connection_factory=FakeConn,
            organization_id=str(org.id),
        )

    with tenant_transaction(org.id):
        assert AuditLog.objects.filter(organization=org, action="egress.blocked").count() == 2


@pytest.mark.django_db(transaction=True)
def test_postgresql_rls_isolates_phase13_security_tables():
    """Verifica RLS real en PostgreSQL para las 5 nuevas tablas multi-tenant de la Fase 13."""
    if connection.vendor != "postgresql":
        pytest.skip("Prueba específica de Row-Level Security en PostgreSQL.")

    _, user = _auth_client("rls13.owner@acme.cl")
    org_a, _ = create_organization(actor=user, name="RLS13 Org A")
    org_b, _ = create_organization(actor=user, name="RLS13 Org B")

    with tenant_transaction(org_a.id):
        SSOProviderConfig.objects.create(
            organization=org_a, name="SSO A", issuer_url="https://a.example", client_id="c1"
        )
        OrganizationKeyEnvelope.objects.create(
            organization=org_a, key_version=1, kms_provider="env", kek_key_id="k1"
        )
        OrganizationAPIKey.objects.create(
            organization=org_a,
            name="Key A",
            key_prefix="nxf_live_aaaa1111",
            key_hash="a" * 64,
            scopes=["workflows:read"],
        )
        SIEMExportConfig.objects.create(
            organization=org_a,
            name="SIEM A",
            endpoint_url="https://siem.a.example",
            encrypted_signing_secret={"v": 1},
        )
        OrganizationEgressRule.objects.create(
            organization=org_a, domain_pattern="api.a.example", allowed_ports=[443]
        )

    models = (
        SSOProviderConfig,
        OrganizationKeyEnvelope,
        OrganizationAPIKey,
        SIEMExportConfig,
        OrganizationEgressRule,
    )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_roles WHERE rolname = 'nexoflow_sec13_rls_role'
                ) THEN
                    CREATE ROLE nexoflow_sec13_rls_role NOLOGIN NOSUPERUSER NOBYPASSRLS;
                END IF;
            END $$;
            GRANT USAGE ON SCHEMA public TO nexoflow_sec13_rls_role;
            GRANT SELECT, INSERT, UPDATE, DELETE
                ON identity_ssoproviderconfig,
                   organizations_organizationkeyenvelope,
                   organizations_organizationapikey,
                   audit_siemexportconfig,
                   integrations_organizationegressrule
                TO nexoflow_sec13_rls_role;
            """
        )

    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET LOCAL ROLE nexoflow_sec13_rls_role;")
            cursor.execute("SELECT set_config('app.current_org_id', '', true);")
            for model in models:
                assert model.objects.count() == 0

            cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [str(org_b.id)])
            for model in models:
                assert model.objects.count() == 0

            cursor.execute("SELECT set_config('app.current_org_id', %s, true);", [str(org_a.id)])
            for model in models:
                assert model.objects.count() == 1
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                REVOKE ALL PRIVILEGES ON
                    identity_ssoproviderconfig,
                    organizations_organizationkeyenvelope,
                    organizations_organizationapikey,
                    audit_siemexportconfig,
                    integrations_organizationegressrule
                FROM nexoflow_sec13_rls_role;
                REVOKE USAGE ON SCHEMA public FROM nexoflow_sec13_rls_role;
                DROP ROLE IF EXISTS nexoflow_sec13_rls_role;
                """
            )
