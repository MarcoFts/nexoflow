"""Validación de Step-Up Auth (verificación MFA reciente <= 5 minutos)."""

import time

from rest_framework import status
from rest_framework.exceptions import APIException

from apps.audit.services import record_audit_event
from apps.identity.models import UserMFADevice

STEP_UP_MAX_AGE_SECONDS = 300


class StepUpRequiredError(APIException):
    """Error 403 estructurado indicando que se requiere verificación MFA reciente."""

    status_code = status.HTTP_403_FORBIDDEN
    default_code = "step_up_required"
    default_detail = "Esta acción crítica requiere verificación MFA reciente (Step-Up Auth)."

    def __init__(self, reason: str = "sensitive_action") -> None:
        super().__init__(
            detail={
                "code": "step_up_required",
                "detail": self.default_detail,
                "reason": reason,
                "max_age_seconds": STEP_UP_MAX_AGE_SECONDS,
            }
        )


def require_step_up(request, *, reason: str, force: bool = False) -> None:
    """Exige verificación MFA reciente (<= 300s) si aplica por usuario, org o acción."""
    if getattr(request, "api_key", None) is not None:
        record_audit_event(
            "auth.step_up.blocked_api_key",
            organization=getattr(request, "organization", None),
            actor=request.user,
            resource_type="step_up",
            metadata={"reason": reason},
        )
        raise StepUpRequiredError(reason=reason)

    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        raise StepUpRequiredError(reason=reason)

    org = getattr(request, "organization", None)
    org_enforces = bool((getattr(org, "settings_json", None) or {}).get("enforce_step_up", False))
    user_has_mfa = UserMFADevice.objects.filter(user=user, is_verified=True).exists()

    if not force and not org_enforces and not user_has_mfa:
        return

    if not user_has_mfa:
        # Si la acción o la organización exige step-up pero el usuario no tiene MFA activo
        if force or org_enforces:
            record_audit_event(
                "auth.step_up.required",
                organization=org,
                actor=user,
                resource_type="step_up",
                metadata={"reason": reason, "has_mfa": False},
            )
            raise StepUpRequiredError(reason=reason)
        return

    verified_ts: int | None = None
    auth_payload = getattr(request, "auth", None)
    if isinstance(auth_payload, dict) and auth_payload.get("mfa_verified_at") is not None:
        verified_ts = int(auth_payload["mfa_verified_at"])
    elif getattr(request, "current_session", None) is not None:
        sess_dt = request.current_session.mfa_verified_at
        if sess_dt is not None:
            verified_ts = int(sess_dt.timestamp())

    now_ts = int(time.time())
    if verified_ts is None or (now_ts - verified_ts) > STEP_UP_MAX_AGE_SECONDS:
        record_audit_event(
            "auth.step_up.required",
            organization=org,
            actor=user,
            resource_type="step_up",
            metadata={"reason": reason, "has_mfa": True},
        )
        raise StepUpRequiredError(reason=reason)
