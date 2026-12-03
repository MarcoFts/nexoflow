"""Tareas periódicas de Celery Beat para control de SLA y escalamiento de aprobaciones."""

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus
from apps.notifications.models import ApprovalRequest, ApprovalStatus, NotificationCategory
from apps.notifications.services import create_notification


@shared_task(name="notifications.check_approval_slas")
def check_approval_slas_task() -> dict[str, int]:
    """Revisa aprobaciones pendientes vencidas o próximas a escalamiento SLA."""
    now = timezone.now()
    org_ids = list(
        ApprovalRequest.objects.filter(status=ApprovalStatus.PENDING)
        .values_list("organization_id", flat=True)
        .distinct()
    )

    expired_count = 0
    escalated_count = 0

    for org_id in org_ids:
        with tenant_transaction(org_id):
            pending_list = list(
                ApprovalRequest.objects.select_for_update(skip_locked=True)
                .select_related("organization", "execution", "node_execution")
                .filter(organization_id=org_id, status=ApprovalStatus.PENDING)
            )
            for approval in pending_list:
                if now > approval.expires_at:
                    approval.status = ApprovalStatus.EXPIRED
                    approval.decided_at = now
                    approval.save(update_fields=["status", "decided_at", "updated_at"])

                    node_exec = approval.node_execution
                    node_exec.status = ExecutionStatus.CANCELLED
                    node_exec.output_json = {"decision": "expired"}
                    node_exec.finished_at = now
                    node_exec.save(
                        update_fields=["status", "output_json", "finished_at", "updated_at"]
                    )

                    execution = approval.execution
                    if execution.status == ExecutionStatus.WAITING_APPROVAL:
                        execution.status = ExecutionStatus.CANCELLED
                        execution.finished_at = now
                        execution.save(update_fields=["status", "finished_at", "updated_at"])

                    create_notification(
                        organization=approval.organization,
                        category=NotificationCategory.APPROVAL,
                        title=f"Aprobación expirada: {approval.workflow_name}",
                        message=f"La solicitud del nodo '{approval.node_id}' expiró por SLA.",
                        resource_type="approval",
                        resource_id=str(approval.id),
                    )
                    record_audit_event(
                        "approval.sla_expired",
                        organization=approval.organization,
                        actor=None,
                        resource_type="approval",
                        resource_id=str(approval.id),
                    )
                    expired_count += 1
                    continue

                if (
                    approval.escalated_at is None
                    and approval.escalation_role
                    and approval.escalate_after_hours
                ):
                    escalate_at = approval.created_at + timedelta(
                        hours=approval.escalate_after_hours
                    )
                    if now >= escalate_at:
                        approval.escalated_at = now
                        approval.save(update_fields=["escalated_at", "updated_at"])
                        create_notification(
                            organization=approval.organization,
                            category=NotificationCategory.APPROVAL,
                            title=f"Escalamiento SLA: {approval.workflow_name}",
                            message=(
                                f"Solicitud '{approval.node_id}' escalada a rol "
                                f"'{approval.escalation_role}'."
                            ),
                            resource_type="approval",
                            resource_id=str(approval.id),
                        )
                        record_audit_event(
                            "approval.sla_escalated",
                            organization=approval.organization,
                            actor=None,
                            resource_type="approval",
                            resource_id=str(approval.id),
                            metadata={"escalation_role": approval.escalation_role},
                        )
                        escalated_count += 1

    return {"expired": expired_count, "escalated": escalated_count}
