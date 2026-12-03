"""Autenticación DRF basada en JWT de acceso vinculado a UserSession activa."""

import jwt
from django.utils import timezone
from rest_framework import authentication, exceptions

from apps.identity.models import User, UserSession
from apps.identity.tokens import decode_token


class SessionJWTAuthentication(authentication.BaseAuthentication):
    """Autentica peticiones Bearer validando que la sesión siga activa y no revocada."""

    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8")
        if not auth_header:
            return None

        parts = auth_header.split()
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
