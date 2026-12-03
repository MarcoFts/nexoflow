"""Emisión y decodificación segura de tokens JWT de acceso y refresh."""

import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.utils import timezone

ACCESS_TOKEN_TTL = timedelta(minutes=15)
MFA_CHALLENGE_TTL = timedelta(minutes=5)
REFRESH_TOKEN_TTL = timedelta(days=7)
SESSION_ABSOLUTE_TTL = timedelta(days=30)
REFRESH_COOKIE_NAME = "nexoflow_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"


def issue_access_token(
    *,
    user_id: str,
    session_id: str,
    amr: list[str] | None = None,
    mfa_verified_at: int | None = None,
) -> str:
    """Emite un JWT de acceso de corta duración (15 minutos) con claims opcionales de MFA."""
    now = timezone.now()
    payload: dict = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_TOKEN_TTL).timestamp()),
    }
    if amr:
        payload["amr"] = amr
    if mfa_verified_at is not None:
        payload["mfa_verified_at"] = int(mfa_verified_at)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def issue_mfa_challenge_token(
    *,
    user_id: str,
    user_agent: str = "",
    ip_hash: str = "",
) -> str:
    """Emite un token temporal (5 min) para completar el segundo factor MFA en login."""
    now = timezone.now()
    payload = {
        "sub": str(user_id),
        "type": "mfa_challenge",
        "ua": user_agent[:255],
        "iph": ip_hash,
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + MFA_CHALLENGE_TTL).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def issue_refresh_token(
    *,
    user_id: str,
    session_id: str,
    session_family_id: str,
    jti: str | None = None,
) -> tuple[str, str, timezone.datetime]:
    """Emite un JWT de refresh rotativo de 7 días y devuelve (token, jti, expires_at)."""
    now = timezone.now()
    expires_at = now + REFRESH_TOKEN_TTL
    token_jti = jti or str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "fam": str(session_family_id),
        "type": "refresh",
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    return encoded, token_jti, expires_at


def decode_token(raw_token: str, *, expected_type: str) -> dict:
    """Decodifica y valida firma, expiración y tipo esperado de un JWT."""
    payload = jwt.decode(raw_token, settings.SECRET_KEY, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Tipo de token inválido.")
    return payload
