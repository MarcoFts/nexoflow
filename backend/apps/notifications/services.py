"""Servicios de aprobaciones Human-in-the-Loop y notificaciones multi-tenant."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus
from apps.notifications.models import (
    ApprovalRequest,
    ApprovalStatus,
    Notification,
    NotificationCategory,
)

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
) -> ApprovalRequest:
    """Aprueba o rechaza una solicitud humana verificando rol requerido y reanuda DAG."""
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
        node_exec = approval.node_execution
        execution = approval.execution

        approval.decided_by = actor
        approval.decided_at = now
        approval.decision_comment = comment.strip()

        if decision == "approved":
            approval.status = ApprovalStatus.APPROVED
            approval.save(
                update_fields=[
                    "status",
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
                "comment": approval.decision_comment,
            }
            node_exec.finished_at = now
            node_exec.save(update_fields=["status", "output_json", "finished_at", "updated_at"])

            execution.status = ExecutionStatus.PENDING
            execution.save(update_fields=["status", "updated_at"])

            create_notification(
                organization=organization,
                category=NotificationCategory.APPROVAL,
                title=f"Aprobación concedida: {approval.workflow_name}",
                message=f"{actor.email} aprobó '{approval.node_id}'. Ejecución reanudada.",
                resource_type="execution",
                resource_id=str(execution.id),
            )
            record_audit_event(
                "approval.approved",
                organization=organization,
                actor=actor,
                resource_type="approval",
                resource_id=str(approval.id),
                metadata={"execution_id": str(execution.id), "node_id": approval.node_id},
            )

            org_id_str = str(organization.id)
            exec_id_str = str(execution.id)
            from apps.execution.tasks import execute_workflow_task

            transaction.on_commit(lambda: execute_workflow_task.delay(org_id_str, exec_id_str))
        else:
            approval.status = ApprovalStatus.REJECTED
            approval.save(
                update_fields=[
                    "status",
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
                "comment": approval.decision_comment,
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
                title=f"Aprobación rechazada: {approval.workflow_name}",
                message=f"{actor.email} rechazó '{approval.node_id}'. Ejecución cancelada.",
                resource_type="execution",
                resource_id=str(execution.id),
            )
            record_audit_event(
                "approval.rejected",
                organization=organization,
                actor=actor,
                resource_type="approval",
                resource_id=str(approval.id),
                metadata={"execution_id": str(execution.id), "node_id": approval.node_id},
            )

        return approval


def mark_notification_read(*, organization, notification: Notification) -> Notification:
    """Marca una notificación como leída dentro de contexto RLS."""
    with tenant_transaction(organization.id):
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at", "updated_at"])
        return notification
