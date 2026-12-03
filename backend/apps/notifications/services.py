"""Servicios de aprobaciones Human-in-the-Loop y notificaciones multi-tenant."""

import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus
from apps.notifications.models import (
    ApprovalRequest,
    ApprovalStatus,
    Notification,
    NotificationCategory,
    SignedApprovalToken,
)
from apps.organizations.models import Membership

_ROLE_RANK: dict[str, int] = {
    "viewer": 0,
    "developer": 0,
    "operator": 1,
    "admin": 2,
    "owner": 3,
}


def create_notification(
    *,
    organization,
    title: str,
    message: str,
    category: str = NotificationCategory.SYSTEM,
    recipient=None,
    resource_type: str = "",
    resource_id: str = "",
) -> Notification:
    """Crea una notificación en la organización dentro de la transacción activa."""
    return Notification.objects.create(
        organization=organization,
        recipient=recipient,
        category=category,
        title=title[:160],
        message=message,
        resource_type=resource_type[:64],
        resource_id=resource_id[:64],
    )


def create_approval_request(
    *,
    organization,
    execution,
    node_execution,
    required_role: str = "operator",
    instructions: str = "",
    timeout_hours: int = 48,
    required_approvals: int = 1,
    escalation_role: str = "",
    escalate_after_hours: int | None = None,
) -> ApprovalRequest:
    """Registra una solicitud de aprobación humana y genera notificación asociada."""
    expires_at = timezone.now() + timedelta(hours=timeout_hours)
    approval, created = ApprovalRequest.objects.get_or_create(
        organization=organization,
        node_execution=node_execution,
        defaults={
            "execution": execution,
            "workflow_name": execution.workflow.name[:150],
            "node_id": node_execution.node_id,
            "required_role": required_role,
            "required_approvals": max(1, int(required_approvals)),
            "escalation_role": (escalation_role or "")[:24],
            "escalate_after_hours": escalate_after_hours,
            "instructions": instructions,
            "status": ApprovalStatus.PENDING,
            "expires_at": expires_at,
        },
    )
    if created:
        create_notification(
            organization=organization,
            category=NotificationCategory.APPROVAL,
            title=f"Aprobación requerida: {execution.workflow.name}",
            message=instructions or f"El nodo '{node_execution.node_id}' espera aprobación.",
            resource_type="approval",
            resource_id=str(approval.id),
        )
    return approval


def cancel_pending_approvals_for_execution(*, organization_id, execution_id) -> int:
    """Cancela solicitudes pendientes cuando la ejecución se cancela manualmente."""
    return (
        ApprovalRequest.objects.for_organization(organization_id)
        .filter(execution_id=execution_id, status=ApprovalStatus.PENDING)
        .update(status=ApprovalStatus.CANCELLED, decided_at=timezone.now())
    )


def decide_approval_request(
    *,
    organization,
    approval: ApprovalRequest,
    actor,
    membership,
    decision: str,
    comment: str = "",
    channel: str = "dashboard",
) -> ApprovalRequest:
    """Aprueba o rechaza una solicitud con soporte de quórum N de M y reanuda DAG."""
    if not getattr(actor, "is_platform_admin", False):
        actor_rank = _ROLE_RANK.get(getattr(membership, "role", ""), 0)
        required_rank = _ROLE_RANK.get(approval.required_role, 1)
        if actor_rank < required_rank:
            raise PermissionDenied(
                f"Esta aprobación requiere rol '{approval.required_role}' o superior."
            )

    if approval.status != ApprovalStatus.PENDING:
        raise ValidationError({"status": f"La solicitud ya está en estado '{approval.status}'."})

    now = timezone.now()
    if now > approval.expires_at:
        with tenant_transaction(organization.id):
            approval.status = ApprovalStatus.EXPIRED
            approval.decided_at = now
            approval.save(update_fields=["status", "decided_at", "updated_at"])
        raise ValidationError({"status": "La solicitud de aprobación expiró."})

    if decision not in {"approved", "rejected"}:
        raise ValidationError({"decision": "La decisión debe ser 'approved' o 'rejected'."})

    with tenant_transaction(organization.id):
        locked_approval = (
            ApprovalRequest.objects.select_for_update()
            .select_related("execution", "node_execution")
            .get(id=approval.id)
        )
        if locked_approval.status != ApprovalStatus.PENDING:
            raise ValidationError(
                {"status": f"La solicitud ya está en estado '{locked_approval.status}'."}
            )

        decisions = list(locked_approval.decisions_json or [])
        actor_id_str = str(actor.id)
        if any(item.get("actor_id") == actor_id_str for item in decisions):
            raise ValidationError({"decision": "Ya registraste tu voto para esta solicitud."})

        clean_comment = comment.strip()
        decisions.append(
            {
                "actor_id": actor_id_str,
                "email": actor.email,
                "decision": decision,
                "comment": clean_comment,
                "channel": channel,
                "decided_at": now.isoformat(),
            }
        )
        locked_approval.decisions_json = decisions
        locked_approval.decided_by = actor
        locked_approval.decided_at = now
        locked_approval.decision_comment = clean_comment

        node_exec = locked_approval.node_execution
        execution = locked_approval.execution

        if decision == "approved":
            approved_count = sum(1 for item in decisions if item.get("decision") == "approved")
            if approved_count < locked_approval.required_approvals:
                locked_approval.save(
                    update_fields=[
                        "decisions_json",
                        "decided_by",
                        "decided_at",
                        "decision_comment",
                        "updated_at",
                    ]
                )
                record_audit_event(
                    "approval.vote_recorded",
                    organization=organization,
                    actor=actor,
                    resource_type="approval",
                    resource_id=str(locked_approval.id),
                    metadata={
                        "approved_count": approved_count,
                        "required_approvals": locked_approval.required_approvals,
                        "channel": channel,
                    },
                )
                return locked_approval

            locked_approval.status = ApprovalStatus.APPROVED
            locked_approval.save(
                update_fields=[
                    "status",
                    "decisions_json",
                    "decided_by",
                    "decided_at",
                    "decision_comment",
                    "updated_at",
                ]
            )

            node_exec.status = ExecutionStatus.COMPLETED
            node_exec.output_json = {
                "decision": "approved",
                "decided_by": actor.email,
                "comment": clean_comment,
                "decisions": decisions,
            }
            node_exec.finished_at = now
            node_exec.save(update_fields=["status", "output_json", "finished_at", "updated_at"])

            execution.status = ExecutionStatus.PENDING
            execution.save(update_fields=["status", "updated_at"])

            create_notification(
                organization=organization,
                category=NotificationCategory.APPROVAL,
                title=f"Aprobación concedida: {locked_approval.workflow_name}",
                message=f"{actor.email} aprobó '{locked_approval.node_id}'. Ejecución reanudada.",
                resource_type="execution",
                resource_id=str(execution.id),
            )
            record_audit_event(
                "approval.approved",
                organization=organization,
                actor=actor,
                resource_type="approval",
                resource_id=str(locked_approval.id),
                metadata={
                    "execution_id": str(execution.id),
                    "node_id": locked_approval.node_id,
                    "channel": channel,
                },
            )

            org_id_str = str(organization.id)
            exec_id_str = str(execution.id)
            from apps.execution.tasks import execute_workflow_task

            transaction.on_commit(lambda: execute_workflow_task.delay(org_id_str, exec_id_str))
        else:
            locked_approval.status = ApprovalStatus.REJECTED
            locked_approval.save(
                update_fields=[
                    "status",
                    "decisions_json",
                    "decided_by",
                    "decided_at",
                    "decision_comment",
                    "updated_at",
                ]
            )

            node_exec.status = ExecutionStatus.CANCELLED
            node_exec.output_json = {
                "decision": "rejected",
                "decided_by": actor.email,
                "comment": clean_comment,
                "decisions": decisions,
            }
            node_exec.finished_at = now
            node_exec.save(update_fields=["status", "output_json", "finished_at", "updated_at"])

            execution.status = ExecutionStatus.CANCELLED
            execution.error_message = f"Aprobación rechazada por {actor.email}"
            execution.finished_at = now
            execution.save(update_fields=["status", "error_message", "finished_at", "updated_at"])

            create_notification(
                organization=organization,
                category=NotificationCategory.APPROVAL,
                title=f"Aprobación rechazada: {locked_approval.workflow_name}",
                message=f"{actor.email} rechazó '{locked_approval.node_id}'. Ejecución cancelada.",
                resource_type="execution",
                resource_id=str(execution.id),
            )
            record_audit_event(
                "approval.rejected",
                organization=organization,
                actor=actor,
                resource_type="approval",
                resource_id=str(locked_approval.id),
                metadata={
                    "execution_id": str(execution.id),
                    "node_id": locked_approval.node_id,
                    "channel": channel,
                },
            )

        return locked_approval


def mark_notification_read(*, organization, notification: Notification) -> Notification:
    """Marca una notificación como leída dentro de contexto RLS."""
    with tenant_transaction(organization.id):
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at", "updated_at"])
        return notification


def _hash_approval_token(raw_token: str) -> str:
    """Calcula el hash SHA-256 del token de aprobación de un solo uso."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_signed_approval_token(
    *,
    organization,
    approval: ApprovalRequest,
    intended_user,
    actor,
    ttl_hours: int = 24,
) -> tuple[SignedApprovalToken, str]:
    """Emite un token opaco de un solo uso para decidir vía enlace firmado."""
    if approval.status != ApprovalStatus.PENDING:
        raise ValidationError(
            {"status": "Solo se pueden emitir enlaces para solicitudes pendientes."}
        )

    raw_token = secrets.token_urlsafe(32)
    expires_at = min(approval.expires_at, timezone.now() + timedelta(hours=ttl_hours))
    with tenant_transaction(organization.id):
        record = SignedApprovalToken.objects.create(
            organization=organization,
            approval=approval,
            intended_user=intended_user,
            token_hash=_hash_approval_token(raw_token),
            expires_at=expires_at,
        )
        record_audit_event(
            "approval.signed_link_created",
            organization=organization,
            actor=actor,
            resource_type="approval",
            resource_id=str(approval.id),
            metadata={"intended_user_id": str(intended_user.id)},
        )
        return record, raw_token


_APPROVAL_LINK_USED_MESSAGE = "Este enlace de aprobación ya fue utilizado."
_APPROVAL_LINK_EXPIRED_MESSAGE = "Este enlace de aprobación ha expirado."


def inspect_signed_approval_token(*, organization_id, raw_token: str) -> SignedApprovalToken:
    """Valida un token firmado en modo solo lectura (sin consumirlo ante bots/scanners)."""
    token_hash = _hash_approval_token(raw_token.strip())
    with tenant_transaction(organization_id):
        record = (
            SignedApprovalToken.objects.for_organization(organization_id)
            .select_related("approval", "approval__execution", "intended_user", "organization")
            .filter(token_hash=token_hash)
            .first()
        )
        if record is None:
            raise NotFound("Enlace de aprobación inválido o no encontrado.")
        if record.used_at is not None:
            raise ValidationError({"token": _APPROVAL_LINK_USED_MESSAGE})
        if timezone.now() > record.expires_at:
            raise ValidationError({"token": _APPROVAL_LINK_EXPIRED_MESSAGE})
        return record


def consume_signed_approval_decision(
    *,
    organization_id,
    raw_token: str,
    decision: str,
    comment: str = "",
) -> ApprovalRequest:
    """Consume el token de un solo uso vía POST explícito y registra la decisión."""
    token_hash = _hash_approval_token(raw_token.strip())
    now = timezone.now()
    with tenant_transaction(organization_id):
        record = (
            SignedApprovalToken.objects.select_for_update()
            .for_organization(organization_id)
            .select_related("approval", "intended_user", "organization")
            .filter(token_hash=token_hash)
            .first()
        )
        if record is None:
            raise NotFound("Enlace de aprobación inválido o no encontrado.")
        if record.used_at is not None:
            raise ValidationError({"token": _APPROVAL_LINK_USED_MESSAGE})
        if now > record.expires_at:
            raise ValidationError({"token": _APPROVAL_LINK_EXPIRED_MESSAGE})

        membership = (
            Membership.objects.for_organization(organization_id)
            .filter(user=record.intended_user, is_active=True)
            .first()
        )
        if membership is None and not getattr(record.intended_user, "is_platform_admin", False):
            raise PermissionDenied("El usuario del enlace ya no pertenece a la organización.")

        record.used_at = now
        record.save(update_fields=["used_at", "updated_at"])

        return decide_approval_request(
            organization=record.organization,
            approval=record.approval,
            actor=record.intended_user,
            membership=membership,
            decision=decision,
            comment=comment,
            channel="signed_link",
        )
