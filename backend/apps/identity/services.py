"""Servicios de dominio para autenticación, sesiones, verificación y recuperación."""

import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

import jwt
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, ValidationError

from apps.audit.services import record_audit_event
from apps.identity.models import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshTokenRecord,
    User,
    UserMFADevice,
    UserSession,
)
from apps.identity.tokens import (
    SESSION_ABSOLUTE_TTL,
    decode_token,
    issue_access_token,
    issue_mfa_challenge_token,
    issue_refresh_token,
)

MAX_FAILED_LOGIN_ATTEMPTS = 5
ACCOUNT_LOCK_DURATION = timedelta(minutes=15)
EMAIL_VERIFICATION_TTL = timedelta(hours=24)
PASSWORD_RESET_TTL = timedelta(hours=1)


def _hash_token(raw_token: str) -> str:
    """Genera un hash SHA-256 determinista para almacenar tokens sin exponer el original."""
    return hashlib.sha256(raw_token.encode()).hexdigest()


def _hash_ip(ip_address: str) -> str:
    """Genera un hash HMAC-SHA256 de la IP del cliente para privacidad en sesiones."""
    if not ip_address:
        return ""
    return hmac.new(
        settings.SECRET_KEY.encode(),
        ip_address.encode(),
        hashlib.sha256,
    ).hexdigest()


def _revoke_session_family(session: UserSession, *, reason: str) -> None:
    """Revoca una sesión completa y todos sus refresh tokens vigentes."""
    now = timezone.now()
    if session.revoked_at is None:
        session.revoked_at = now
        session.revocation_reason = reason
        session.save(update_fields=["revoked_at", "revocation_reason", "updated_at"])
    session.refresh_tokens.filter(revoked_at__isnull=True).update(revoked_at=now)


@transaction.atomic
def register_user(*, email: str, full_name: str, password: str) -> tuple[User, str]:
    """Registra un usuario nuevo, valida contraseña y genera token de verificación."""
    normalized_email = email.strip().lower()
    if User.objects.filter(email=normalized_email).exists():
        raise ValidationError({"email": "Ya existe una cuenta registrada con este correo."})

    candidate = User(email=normalized_email, full_name=full_name.strip())
    try:
        validate_password(password, user=candidate)
    except DjangoValidationError as exc:
        raise ValidationError({"password": list(exc.messages)}) from exc

    user = User.objects.create_user(
        email=normalized_email,
        password=password,
        full_name=full_name.strip(),
    )

    raw_token = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + EMAIL_VERIFICATION_TTL,
    )

    send_mail(
        subject="Verifica tu correo en NexoFlow",
        message=f"Tu token de verificación de correo es: {raw_token}",
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@nexoflow.local"),
        recipient_list=[user.email],
        fail_silently=True,
    )
    record_audit_event("auth.register", actor=user, resource_type="user", resource_id=str(user.id))
    return user, raw_token


def create_session_for_user(
    *,
    user: User,
    user_agent: str = "",
    ip_address: str = "",
    amr: list[str] | None = None,
    mfa_verified_at=None,
) -> tuple[UserSession, str, str]:
    """Crea una UserSession rotativa y emite el par access/refresh JWT."""
    now = timezone.now()
    initial_jti = uuid.uuid4()
    session = UserSession.objects.create(
        user=user,
        current_jti=initial_jti,
        user_agent=user_agent[:255],
        ip_hash=_hash_ip(ip_address),
        absolute_expires_at=now + SESSION_ABSOLUTE_TTL,
        mfa_verified_at=mfa_verified_at,
    )
    refresh_token, jti_str, refresh_exp = issue_refresh_token(
        user_id=str(user.id),
        session_id=str(session.id),
        session_family_id=str(session.session_family_id),
        jti=str(initial_jti),
    )
    RefreshTokenRecord.objects.create(
        session=session,
        jti=jti_str,
        expires_at=refresh_exp,
    )
    mfa_ts = int(mfa_verified_at.timestamp()) if mfa_verified_at is not None else None
    access_token = issue_access_token(
        user_id=str(user.id),
        session_id=str(session.id),
        amr=amr,
        mfa_verified_at=mfa_ts,
    )
    return session, access_token, refresh_token


def login_user(
    *,
    email: str,
    password: str,
    user_agent: str = "",
    ip_address: str = "",
) -> dict:
    """Autentica usuario con control de fuerza bruta y flujo MFA de 2 fases si aplica."""
    normalized_email = email.strip().lower()
    user = User.objects.filter(email=normalized_email).first()

    if user is None:
        raise AuthenticationFailed("Credenciales inválidas.")

    if not user.is_active:
        raise AuthenticationFailed("Credenciales inválidas.")

    if user.is_locked():
        record_audit_event(
            "auth.login.blocked",
            actor=user,
            resource_type="user",
            resource_id=str(user.id),
            metadata={"reason": "account_locked"},
        )
        raise AuthenticationFailed("Cuenta temporalmente bloqueada. Intenta más tarde.")

    if not user.check_password(password):
        user.failed_login_attempts += 1
        update_fields = ["failed_login_attempts", "updated_at"]
        if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = timezone.now() + ACCOUNT_LOCK_DURATION
            update_fields.append("locked_until")
        user.save(update_fields=update_fields)
        record_audit_event(
            "auth.login.failed",
            actor=user,
            resource_type="user",
            resource_id=str(user.id),
            metadata={"attempts": user.failed_login_attempts},
        )
        raise AuthenticationFailed("Credenciales inválidas.")

    with transaction.atomic():
        if user.failed_login_attempts or user.locked_until:
            user.failed_login_attempts = 0
            user.locked_until = None
            user.save(update_fields=["failed_login_attempts", "locked_until", "updated_at"])

        verified_devices = list(
            UserMFADevice.objects.filter(user=user, is_verified=True).values_list(
                "device_type", flat=True
            )
        )
        if verified_devices:
            challenge_token = issue_mfa_challenge_token(
                user_id=str(user.id),
                user_agent=user_agent,
                ip_hash=_hash_ip(ip_address),
            )
            record_audit_event(
                "auth.login.mfa_challenge",
                actor=user,
                resource_type="user",
                resource_id=str(user.id),
                metadata={"methods": sorted(set(verified_devices))},
            )
            return {
                "mfa_required": True,
                "mfa_challenge_token": challenge_token,
                "methods": sorted(set(verified_devices)),
                "user": user,
            }

        session, access_token, refresh_token = create_session_for_user(
            user=user,
            user_agent=user_agent,
            ip_address=ip_address,
            amr=["pwd"],
        )
        record_audit_event(
            "auth.login.success",
            actor=user,
            resource_type="session",
            resource_id=str(session.id),
        )
        return {
            "mfa_required": False,
            "user": user,
            "session": session,
            "access_token": access_token,
            "refresh_token": refresh_token,
        }


def verify_mfa_login_challenge(
    *,
    mfa_challenge_token: str,
    code: str = "",
    recovery_code: str = "",
    webauthn_assertion: dict | None = None,
    user_agent: str = "",
    ip_address: str = "",
) -> tuple[User, UserSession, str, str]:
    """Completa la fase 2 del login validando TOTP, código de respaldo o Passkey."""
    from apps.identity.mfa import verify_user_mfa_factor

    try:
        payload = decode_token(mfa_challenge_token, expected_type="mfa_challenge")
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed("Challenge MFA inválido o expirado.") from exc

    user = User.objects.filter(id=payload.get("sub"), is_active=True).first()
    if user is None:
        raise AuthenticationFailed("Usuario no válido.")

    method = verify_user_mfa_factor(
        user=user,
        code=code,
        recovery_code=recovery_code,
        webauthn_assertion=webauthn_assertion,
        purpose="auth",
    )
    now = timezone.now()
    session, access_token, refresh_token = create_session_for_user(
        user=user,
        user_agent=user_agent,
        ip_address=ip_address,
        amr=["pwd", method],
        mfa_verified_at=now,
    )
    record_audit_event(
        "auth.login.mfa_verified",
        actor=user,
        resource_type="session",
        resource_id=str(session.id),
        metadata={"method": method},
    )
    return user, session, access_token, refresh_token


def perform_step_up_verification(
    *,
    user: User,
    session: UserSession,
    code: str = "",
    recovery_code: str = "",
    webauthn_assertion: dict | None = None,
) -> tuple[str, int]:
    """Eleva la sesión actual con verificación MFA reciente (Step-Up <= 5 min)."""
    from apps.identity.mfa import verify_user_mfa_factor

    method = verify_user_mfa_factor(
        user=user,
        code=code,
        recovery_code=recovery_code,
        webauthn_assertion=webauthn_assertion,
        purpose="auth",
    )
    now = timezone.now()
    session.mfa_verified_at = now
    session.save(update_fields=["mfa_verified_at", "updated_at"])
    verified_ts = int(now.timestamp())
    access_token = issue_access_token(
        user_id=str(user.id),
        session_id=str(session.id),
        amr=["pwd", method],
        mfa_verified_at=verified_ts,
    )
    record_audit_event(
        "auth.step_up.verified",
        actor=user,
        resource_type="session",
        resource_id=str(session.id),
        metadata={"method": method},
    )
    return access_token, verified_ts


def refresh_session(*, raw_refresh_token: str) -> tuple[UserSession, str, str]:
    """Rota el refresh token de un solo uso y revoca toda la familia ante replay."""
    if not raw_refresh_token:
        raise AuthenticationFailed("No se proporcionó token de renovación.")

    try:
        payload = decode_token(raw_refresh_token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        raise AuthenticationFailed("Token de renovación inválido o expirado.") from exc

    session_id = payload.get("sid")
    token_jti = payload.get("jti")
    if not session_id or not token_jti:
        raise AuthenticationFailed("Token de renovación malformado.")

    error_detail: str | None = None
    with transaction.atomic():
        session = (
            UserSession.objects.select_for_update()
            .select_related("user")
            .filter(id=session_id)
            .first()
        )
        if session is None or not session.user.is_active:
            raise AuthenticationFailed("Sesión inválida.")

        if not session.is_valid():
            _revoke_session_family(session, reason="session_expired_or_revoked")
            error_detail = "Sesión expirada o revocada."
        else:
            record = (
                RefreshTokenRecord.objects.select_for_update()
                .filter(session=session, jti=token_jti)
                .first()
            )
            if record is None:
                _revoke_session_family(session, reason="unknown_refresh_jti")
                error_detail = "Token de renovación inválido."
            elif record.rotated_at is not None or record.revoked_at is not None:
                # Detección de replay: token ya rotado o revocado reutilizado
                _revoke_session_family(session, reason="refresh_token_replay_detected")
                record_audit_event(
                    "auth.session.replay_detected",
                    actor=session.user,
                    resource_type="session",
                    resource_id=str(session.id),
                    metadata={"reused_jti": str(token_jti)},
                )
                error_detail = (
                    "Se detectó reutilización del token; la sesión fue revocada por seguridad."
                )
            else:
                now = timezone.now()
                if record.expires_at <= now:
                    _revoke_session_family(session, reason="refresh_token_expired")
                    error_detail = "Token de renovación expirado."
                else:
                    record.rotated_at = now
                    record.save(update_fields=["rotated_at", "updated_at"])

                    new_jti = uuid.uuid4()
                    new_refresh, _, new_exp = issue_refresh_token(
                        user_id=str(session.user_id),
                        session_id=str(session.id),
                        session_family_id=str(session.session_family_id),
                        jti=str(new_jti),
                    )
                    RefreshTokenRecord.objects.create(
                        session=session,
                        jti=new_jti,
                        expires_at=new_exp,
                    )
                    session.current_jti = new_jti
                    session.last_seen_at = now
                    session.save(update_fields=["current_jti", "last_seen_at", "updated_at"])

                    mfa_ts = (
                        int(session.mfa_verified_at.timestamp())
                        if session.mfa_verified_at is not None
                        else None
                    )
                    new_access = issue_access_token(
                        user_id=str(session.user_id),
                        session_id=str(session.id),
                        mfa_verified_at=mfa_ts,
                    )
                    return session, new_access, new_refresh

    raise AuthenticationFailed(error_detail or "Token de renovación inválido.")


@transaction.atomic
def logout_session(*, raw_refresh_token: str | None, current_session: UserSession | None) -> None:
    """Cierra y revoca la sesión actual identificada por token o cookie."""
    target = current_session
    if target is None and raw_refresh_token:
        try:
            payload = decode_token(raw_refresh_token, expected_type="refresh")
            target = UserSession.objects.filter(id=payload.get("sid")).first()
        except jwt.PyJWTError:
            target = None

    if target is not None:
        _revoke_session_family(target, reason="user_logout")
        record_audit_event(
            "auth.logout",
            actor=target.user,
            resource_type="session",
            resource_id=str(target.id),
        )


@transaction.atomic
def revoke_all_user_sessions(*, user: User, reason: str = "logout_all") -> int:
    """Revoca todas las sesiones activas de un usuario."""
    now = timezone.now()
    active_sessions = list(user.sessions.filter(revoked_at__isnull=True))
    for session in active_sessions:
        _revoke_session_family(session, reason=reason)
    if active_sessions:
        record_audit_event(
            "auth.sessions.revoked_all",
            actor=user,
            resource_type="user",
            resource_id=str(user.id),
            metadata={
                "count": len(active_sessions),
                "reason": reason,
                "revoked_at": now.isoformat(),
            },
        )
    return len(active_sessions)


@transaction.atomic
def revoke_session_by_id(*, user: User, session_id: uuid.UUID) -> None:
    """Revoca una sesión específica perteneciente al usuario autenticado."""
    session = user.sessions.filter(id=session_id).first()
    if session is None:
        raise ValidationError({"session": "Sesión no encontrada."})
    _revoke_session_family(session, reason="revoked_by_user")
    record_audit_event(
        "auth.session.revoked",
        actor=user,
        resource_type="session",
        resource_id=str(session.id),
    )


@transaction.atomic
def verify_email_token(*, raw_token: str) -> User:
    """Verifica el correo electrónico consumiendo el token de un solo uso."""
    token_hash = _hash_token(raw_token.strip())
    record = (
        EmailVerificationToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=token_hash)
        .first()
    )
    now = timezone.now()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise ValidationError({"token": "Token de verificación inválido o expirado."})  # nosec B105

    record.used_at = now
    record.save(update_fields=["used_at", "updated_at"])

    user = record.user
    user.is_email_verified = True
    user.email_verified_at = now
    user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])

    record_audit_event(
        "auth.email.verified",
        actor=user,
        resource_type="user",
        resource_id=str(user.id),
    )
    return user


@transaction.atomic
def request_password_reset(*, email: str) -> str | None:
    """Genera token de recuperación sin revelar si el correo existe."""
    normalized_email = email.strip().lower()
    user = User.objects.filter(email=normalized_email, is_active=True).first()
    if user is None:
        return None

    raw_token = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash_token(raw_token),
        expires_at=timezone.now() + PASSWORD_RESET_TTL,
    )
    send_mail(
        subject="Recuperación de contraseña en NexoFlow",
        message=f"Tu token de recuperación es: {raw_token}",
        from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@nexoflow.local"),
        recipient_list=[user.email],
        fail_silently=True,
    )
    record_audit_event(
        "auth.password_reset.requested",
        actor=user,
        resource_type="user",
        resource_id=str(user.id),
    )
    return raw_token


@transaction.atomic
def confirm_password_reset(*, raw_token: str, new_password: str) -> User:
    """Restablece la contraseña y revoca todas las sesiones activas del usuario."""
    token_hash = _hash_token(raw_token.strip())
    record = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=token_hash)
        .first()
    )
    now = timezone.now()
    if record is None or record.used_at is not None or record.expires_at <= now:
        raise ValidationError({"token": "Token de recuperación inválido o expirado."})  # nosec B105

    user = record.user
    try:
        validate_password(new_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"new_password": list(exc.messages)}) from exc

    record.used_at = now
    record.save(update_fields=["used_at", "updated_at"])

    user.set_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(update_fields=["password", "failed_login_attempts", "locked_until", "updated_at"])

    revoke_all_user_sessions(user=user, reason="password_reset")
    record_audit_event(
        "auth.password_reset.confirmed",
        actor=user,
        resource_type="user",
        resource_id=str(user.id),
    )
    return user
