"""Servicios de federación SSO empresarial (OIDC + PKCE S256 + JWKS + JIT)."""

import base64
import contextlib
import hashlib
import json
import secrets
import threading
import time
from typing import Any
from urllib.parse import urlencode

import jwt
import redis
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError

from apps.audit.services import record_audit_event
from apps.core.crypto import EncryptedPayload, EnvKeyProvider, TenantSecretCipher
from apps.core.tenancy import tenant_transaction
from apps.identity.models import SSOProviderConfig, User, UserSession
from apps.identity.services import _hash_ip, create_session_for_user
from apps.integrations.ssrf import SSRFBlockedError, safe_https_request, validate_url_syntax
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole

_OIDC_STATE_TTL = 300
_LOCAL_OIDC_STATES: dict[str, tuple[float, dict[str, Any]]] = {}
_OIDC_LOCK = threading.Lock()


def _get_redis_client() -> redis.Redis:
    return redis.Redis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def _pkce_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _store_oidc_state(state: str, data: dict[str, Any]) -> None:
    key = f"nexoflow:oidc:state:{state}"
    payload = json.dumps(data)
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        client.setex(key, _OIDC_STATE_TTL, payload)
    except Exception:  # noqa: BLE001
        with _OIDC_LOCK:
            _LOCAL_OIDC_STATES[key] = (time.monotonic() + _OIDC_STATE_TTL, data)
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()


def _pop_oidc_state(state: str) -> dict[str, Any]:
    key = f"nexoflow:oidc:state:{state}"
    raw_value: str | None = None
    client: redis.Redis | None = None
    try:
        client = _get_redis_client()
        raw_value = client.get(key)
        if raw_value:
            client.delete(key)
    except Exception:  # noqa: BLE001
        raw_value = None
    finally:
        if client is not None:
            with contextlib.suppress(Exception):
                client.close()

    if raw_value:
        return json.loads(raw_value)

    with _OIDC_LOCK:
        item = _LOCAL_OIDC_STATES.pop(key, None)
    if item is None:
        raise AuthenticationFailed("Estado OIDC inválido o expirado.")
    expires_at, data = item
    if time.monotonic() > expires_at:
        raise AuthenticationFailed("Estado OIDC expirado.")
    return data


def _default_http_get_json(url: str) -> dict[str, Any]:
    response = safe_https_request(method="GET", url=url, timeout_seconds=10)
    if response.status_code >= 400 or not isinstance(response.json_body, dict):
        raise AuthenticationFailed("No fue posible consultar el endpoint OIDC.")
    return response.json_body


def _default_http_post_form(url: str, form_data: dict[str, str]) -> dict[str, Any]:
    encoded = urlencode(form_data).encode("utf-8")
    response = safe_https_request(
        method="POST",
        url=url,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=encoded,
        timeout_seconds=10,
    )
    if response.status_code >= 400 or not isinstance(response.json_body, dict):
        raise AuthenticationFailed("Falló el intercambio de código OIDC.")
    return response.json_body


def create_sso_provider(
    *,
    organization: Organization,
    actor,
    data: dict[str, Any],
) -> SSOProviderConfig:
    """Crea un proveedor SSO OIDC validando URLs contra SSRF y cifrando client_secret."""
    for field in ("issuer_url", "authorization_endpoint", "token_endpoint", "jwks_uri"):
        val = (data.get(field) or "").strip()
        if val:
            try:
                validate_url_syntax(val)
            except SSRFBlockedError as exc:
                raise ValidationError({field: str(exc)}) from exc

    cipher = TenantSecretCipher(EnvKeyProvider.from_env())
    with tenant_transaction(organization.id):
        if (
            SSOProviderConfig.objects.for_organization(organization.id)
            .filter(name=data["name"])
            .exists()
        ):
            raise ValidationError({"name": "Ya existe un proveedor SSO con este nombre."})

        provider = SSOProviderConfig(
            organization=organization,
            name=str(data["name"]).strip(),
            issuer_url=str(data["issuer_url"]).strip().rstrip("/"),
            authorization_endpoint=str(data.get("authorization_endpoint", "")).strip(),
            token_endpoint=str(data.get("token_endpoint", "")).strip(),
            jwks_uri=str(data.get("jwks_uri", "")).strip(),
            client_id=str(data["client_id"]).strip(),
            allowed_domains=[
                str(d).strip().lower()
                for d in (data.get("allowed_domains") or [])
                if str(d).strip()
            ],
            group_role_mapping_json=dict(data.get("group_role_mapping_json") or {}),
            default_role=str(data.get("default_role") or OrganizationRole.VIEWER),
            jit_provisioning=bool(data.get("jit_provisioning", True)),
            enforce_sso=bool(data.get("enforce_sso", False)),
            is_active=bool(data.get("is_active", True)),
        )
        raw_secret = str(data.get("client_secret", "")).strip()
        if raw_secret:
            provider.encrypted_client_secret = cipher.encrypt(
                raw_secret,
                organization_id=str(organization.id),
                record_id=str(provider.id),
                field_name="sso_client_secret",
            ).to_dict()
        provider.save()

        record_audit_event(
            "security.sso.created",
            organization=organization,
            actor=actor,
            resource_type="sso_provider",
            resource_id=str(provider.id),
            metadata={"name": provider.name, "issuer_url": provider.issuer_url},
        )
        return provider


def start_oidc_login(
    *,
    redirect_uri: str,
    organization_id=None,
    organization_slug: str | None = None,
    provider_id=None,
) -> dict[str, str]:
    """Inicia flujo Authorization Code + PKCE S256 guardando state/nonce en Redis."""
    org = None
    if organization_id:
        org = Organization.objects.filter(id=organization_id, is_active=True).first()
    elif organization_slug:
        org = Organization.objects.filter(
            slug=organization_slug.strip().lower(), is_active=True
        ).first()
    if org is None:
        raise NotFound("Organización no encontrada para SSO.")

    with tenant_transaction(org.id):
        qs = SSOProviderConfig.objects.for_organization(org.id).filter(is_active=True)
        if provider_id:
            qs = qs.filter(id=provider_id)
        provider = qs.first()
        if provider is None:
            raise NotFound("Proveedor SSO OIDC activo no encontrado.")

    auth_endpoint = provider.authorization_endpoint or f"{provider.issuer_url}/authorize"
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    code_challenge = _pkce_challenge(code_verifier)

    _store_oidc_state(
        state,
        {
            "organization_id": str(org.id),
            "provider_id": str(provider.id),
            "nonce": nonce,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
        },
    )

    params = urlencode(
        {
            "response_type": "code",
            "client_id": provider.client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return {
        "authorization_url": f"{auth_endpoint}?{params}",
        "state": state,
        "provider_id": str(provider.id),
    }


def _verify_oidc_id_token(
    *,
    id_token: str,
    provider: SSOProviderConfig,
    expected_nonce: str,
    http_get_json,
) -> dict[str, Any]:
    jwks_url = provider.jwks_uri or f"{provider.issuer_url}/.well-known/jwks.json"
    jwks = http_get_json(jwks_url)
    keys = jwks.get("keys") or []
    if not keys:
        raise AuthenticationFailed("JWKS del proveedor SSO no contiene claves.")

    header = jwt.get_unverified_header(id_token)
    kid = header.get("kid")
    matching_jwk = next((k for k in keys if not kid or k.get("kid") == kid), None)
    if matching_jwk is None:
        raise AuthenticationFailed("Clave pública JWKS no encontrada para el id_token.")

    public_key = jwt.PyJWK.from_dict(matching_jwk).key
    try:
        claims = jwt.decode(
            id_token,
            key=public_key,
            algorithms=["RS256", "ES256"],
            audience=provider.client_id,
            issuer=provider.issuer_url,
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed(f"id_token OIDC inválido: {exc}") from exc

    if claims.get("nonce") != expected_nonce:
        raise AuthenticationFailed("Nonce OIDC inválido.")
    return claims


def complete_oidc_callback(
    *,
    state: str,
    code: str,
    user_agent: str = "",
    ip_address: str = "",
    http_get_json=None,
    http_post_form=None,
) -> tuple[User, UserSession, str, str, Organization]:
    """Valida callback OIDC (PKCE + JWKS), aprovisiona usuario/membresía JIT y emite sesión."""
    get_json = http_get_json or _default_http_get_json
    post_form = http_post_form or _default_http_post_form
    state_data = _pop_oidc_state(state)

    org = Organization.objects.filter(id=state_data["organization_id"], is_active=True).first()
    if org is None:
        raise AuthenticationFailed("Organización inválida para callback SSO.")

    with tenant_transaction(org.id):
        provider = (
            SSOProviderConfig.objects.for_organization(org.id)
            .filter(id=state_data["provider_id"], is_active=True)
            .first()
        )
        if provider is None:
            raise AuthenticationFailed("Proveedor SSO inválido o desactivado.")

    token_url = provider.token_endpoint or f"{provider.issuer_url}/oauth/token"
    form_payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": state_data["redirect_uri"],
        "client_id": provider.client_id,
        "code_verifier": state_data["code_verifier"],
    }
    if provider.encrypted_client_secret:
        cipher = TenantSecretCipher(EnvKeyProvider.from_env())
        form_payload["client_secret"] = cipher.decrypt(
            EncryptedPayload.from_dict(provider.encrypted_client_secret),
            organization_id=str(org.id),
            record_id=str(provider.id),
            field_name="sso_client_secret",
        )

    token_resp = post_form(token_url, form_payload)
    id_token = str(token_resp.get("id_token", "")).strip()
    if not id_token:
        raise AuthenticationFailed("La respuesta OIDC no incluyó id_token.")

    claims = _verify_oidc_id_token(
        id_token=id_token,
        provider=provider,
        expected_nonce=state_data["nonce"],
        http_get_json=get_json,
    )

    email = str(claims.get("email", "")).strip().lower()
    if not email or "@" not in email:
        raise AuthenticationFailed("El id_token OIDC no incluye un correo válido.")
    if claims.get("email_verified") is False:
        raise AuthenticationFailed("El correo en el proveedor SSO no está verificado.")

    domain = email.split("@", 1)[1]
    if provider.allowed_domains and domain not in [d.lower() for d in provider.allowed_domains]:
        raise AuthenticationFailed("El dominio de correo no está autorizado por la política SSO.")

    groups = claims.get("groups") or []
    mapped_role = provider.default_role
    if isinstance(groups, list) and isinstance(provider.group_role_mapping_json, dict):
        for grp in groups:
            candidate_role = provider.group_role_mapping_json.get(str(grp))
            if candidate_role in OrganizationRole.values:
                mapped_role = candidate_role
                break

    with transaction.atomic():
        user = User.objects.filter(email=email).first()
        if user is None:
            if not provider.jit_provisioning:
                raise AuthenticationFailed(
                    "El usuario no existe y JIT provisioning está desactivado."
                )
            full_name = str(claims.get("name") or email.split("@", 1)[0]).strip()[:150]
            user = User.objects.create_user(
                email=email,
                password=None,
                full_name=full_name,
                is_email_verified=True,
                email_verified_at=timezone.now(),
            )
        elif not user.is_active:
            raise AuthenticationFailed("La cuenta de usuario está desactivada.")

        with tenant_transaction(org.id):
            membership = Membership.objects.filter(organization=org, user=user).first()
            if membership is None:
                if not provider.jit_provisioning:
                    raise AuthenticationFailed("El usuario no tiene membresía en la organización.")
                Membership.objects.create(organization=org, user=user, role=mapped_role)
            elif not membership.is_active:
                raise AuthenticationFailed("La membresía del usuario está inactiva.")

        session, access_token, refresh_token = create_session_for_user(
            user=user,
            user_agent=user_agent,
            ip_address=ip_address,
            amr=["sso"],
        )
        record_audit_event(
            "auth.sso.login.success",
            organization=org,
            actor=user,
            resource_type="sso_provider",
            resource_id=str(provider.id),
            metadata={"email": email, "ip_hash": _hash_ip(ip_address)},
        )
        return user, session, access_token, refresh_token, org
