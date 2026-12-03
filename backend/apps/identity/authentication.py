"""Autenticación DRF basada en JWT de acceso y API Keys con scopes."""

import hashlib
import hmac

import jwt
from django.utils import timezone
from rest_framework import authentication, exceptions

from apps.core.tenancy import tenant_transaction
from apps.identity.models import User, UserSession
from apps.identity.tokens import decode_token
from apps.organizations.models import OrganizationAPIKey


class APIKeyPrincipal:
    """Identidad sintética para peticiones máquina-a-máquina autenticadas por API Key."""

    is_authenticated = True
    is_active = True
    is_platform_admin = False
    is_staff = False
    is_superuser = False

    def __init__(self, api_key: OrganizationAPIKey) -> None:
        self.api_key = api_key
        self.api_key_id = api_key.id
        self.id = f"apikey:{api_key.id}"
        self.pk = self.id
        self.email = f"apikey+{api_key.key_prefix}@nexoflow.local"
        self.full_name = api_key.name

    def __str__(self) -> str:
        return f"APIKey({self.api_key.key_prefix})"


class SessionJWTAuthentication(authentication.BaseAuthentication):
    """Autentica peticiones Bearer validando que la sesión siga activa y no revocada."""

    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if not auth_header:
            return None

        parts = auth_header.split()
        if parts[0].lower() == APIKeyAuthentication.keyword.lower():
            return None
        if len(parts) != 2 or parts[0].lower() != self.keyword.lower():
            raise exceptions.AuthenticationFailed("Cabecera Authorization inválida.")

        raw_token = parts[1]
        try:
            payload = decode_token(raw_token, expected_type="access")
        except jwt.PyJWTError as exc:
            raise exceptions.AuthenticationFailed("Token de acceso inválido o expirado.") from exc

        user_id = payload.get("sub")
        session_id = payload.get("sid")
        if not user_id or not session_id:
            raise exceptions.AuthenticationFailed("Claims de sesión incompletos.")

        try:
            session = UserSession.objects.select_related("user").get(id=session_id, user_id=user_id)
        except UserSession.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed("Sesión no encontrada.") from exc

        user: User = session.user
        if not user.is_active:
            raise exceptions.AuthenticationFailed("Cuenta de usuario inactiva.")

        if not session.is_valid():
            raise exceptions.AuthenticationFailed("Sesión revocada o expirada.")

        request.current_session = session
        session.last_seen_at = timezone.now()
        session.save(update_fields=["last_seen_at"])
        return (user, payload)

    def authenticate_header(self, request) -> str:
        return self.keyword


class APIKeyAuthentication(authentication.BaseAuthentication):
    """Autentica peticiones máquina-a-máquina mediante 'Authorization: ApiKey <token>'."""

    keyword = "ApiKey"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if not auth_header:
            return None

        parts = auth_header.split()
        if parts[0].lower() != self.keyword.lower():
            return None
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed("Cabecera ApiKey inválida.")

        raw_key = parts[1].strip()
        if not raw_key.startswith("nxf_live_") or len(raw_key) < 20:
            raise exceptions.AuthenticationFailed("Formato de API Key inválido.")

        resolver_match = getattr(request, "resolver_match", None)
        org_id = (resolver_match.kwargs.get("org_id") if resolver_match else None) or None
        if not org_id:
            raise exceptions.AuthenticationFailed(
                "Las API Keys solo pueden utilizarse en endpoints acotados a una organización."
            )

        key_prefix = raw_key[:17]
        candidate_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        now = timezone.now()

        with tenant_transaction(org_id):
            api_key = (
                OrganizationAPIKey.objects.select_related("organization")
                .for_organization(org_id)
                .filter(key_prefix=key_prefix, revoked_at__isnull=True)
                .first()
            )
            if api_key is None or not hmac.compare_digest(api_key.key_hash, candidate_hash):
                raise exceptions.AuthenticationFailed("API Key inválida o revocada.")
            if not api_key.organization.is_active:
                raise exceptions.AuthenticationFailed("La organización está inactiva.")
            if api_key.expires_at is not None and api_key.expires_at <= now:
                raise exceptions.AuthenticationFailed("La API Key ha expirado.")

            api_key.last_used_at = now
            api_key.save(update_fields=["last_used_at", "updated_at"])

        request.api_key = api_key
        return (APIKeyPrincipal(api_key), {"type": "api_key", "scopes": list(api_key.scopes or [])})

    def authenticate_header(self, request) -> str:
        return self.keyword
