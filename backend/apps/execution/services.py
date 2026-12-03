"""Servicios de orquestación, idempotencia, cancelación y reintento de ejecuciones."""

import uuid
from typing import Any

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.tenancy import tenant_transaction
from apps.execution.models import ExecutionStatus, WorkflowExecution
from apps.execution.tasks import execute_workflow_task
from apps.workflows.models import Workflow, WorkflowStatus


def start_workflow_execution(
    *,
    organization,
    workflow: Workflow,
    actor,
    trigger_payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> tuple[WorkflowExecution, bool]:
    """Encola una ejecución idempotente de la última versión válida del workflow."""
    if workflow.status == WorkflowStatus.ARCHIVED:
        raise ValidationError({"workflow": "No es posible ejecutar un workflow archivado."})

    latest_version = workflow.versions.order_by("-version_number").first()
    if latest_version is None or not latest_version.is_valid:
        raise ValidationError(
            {"workflow": "La última versión del workflow contiene errores de validación."}
        )

    resolved_key = (idempotency_key or "").strip() or str(uuid.uuid4())

    with tenant_transaction(organization.id):
        existing = (
            WorkflowExecution.objects.for_organization(organization.id)
            .filter(idempotency_key=resolved_key)
            .first()
        )
        if existing is not None:
            return existing, False

        safe_payload = redact_value(trigger_payload or {})
        execution = WorkflowExecution.objects.create(
            organization=organization,
            workflow=workflow,
            workflow_version=latest_version,
            status=ExecutionStatus.PENDING,
            idempotency_key=resolved_key,
            trigger_payload=safe_payload,
            triggered_by=actor,
        )
        record_audit_event(
            "execution.queued",
            organization=organization,
            actor=actor,
            resource_type="execution",
            resource_id=str(execution.id),
            metadata={
                "workflow_id": str(workflow.id),
                "version": latest_version.version_number,
                "idempotency_key": resolved_key,
            },
        )
        org_id_str = str(organization.id)
        exec_id_str = str(execution.id)
        transaction.on_commit(lambda: execute_workflow_task.delay(org_id_str, exec_id_str))
        return execution, True


def cancel_workflow_execution(
    *, organization, execution: WorkflowExecution, actor
) -> WorkflowExecution:
    """Cancela una ejecución activa o en espera de aprobación de forma segura."""
    cancellable = {
        ExecutionStatus.PENDING,
        ExecutionStatus.RUNNING,
        ExecutionStatus.WAITING_APPROVAL,
    }
    if execution.status not in cancellable:
        raise ValidationError(
            {"status": f"No se puede cancelar una ejecución en estado '{execution.status}'."}
        )

    with tenant_transaction(organization.id):
        from apps.notifications.services import cancel_pending_approvals_for_execution

        execution.status = ExecutionStatus.CANCELLED
        execution.save(update_fields=["status", "updated_at"])
        cancel_pending_approvals_for_execution(
            organization_id=organization.id,
            execution_id=execution.id,
        )
        record_audit_event(
            "execution.cancelled",
            organization=organization,
            actor=actor,
            resource_type="execution",
            resource_id=str(execution.id),
        )
        return execution


def retry_workflow_execution(
    *, organization, execution: WorkflowExecution, actor
) -> WorkflowExecution:
    """Reintenta una ejecución fallida preservando nodos ya completados (idempotencia)."""
    if execution.status != ExecutionStatus.FAILED:
        raise ValidationError(
            {"status": "Solo se pueden reintentar ejecuciones en estado 'failed'."}
        )
    if execution.retry_count >= execution.max_retries:
        raise ValidationError(
            {"retry": "Se alcanzó el máximo de reintentos permitidos para esta ejecución."}
        )

    with tenant_transaction(organization.id):
        execution.node_executions.filter(status=ExecutionStatus.FAILED).update(
            status=ExecutionStatus.PENDING,
            error_message="",
        )
        execution.status = ExecutionStatus.PENDING
        execution.error_message = ""
        execution.retry_count += 1
        execution.save(update_fields=["status", "error_message", "retry_count", "updated_at"])

        record_audit_event(
            "execution.retried",
            organization=organization,
            actor=actor,
            resource_type="execution",
            resource_id=str(execution.id),
            metadata={"retry_count": execution.retry_count},
        )
        org_id_str = str(organization.id)
        exec_id_str = str(execution.id)
        transaction.on_commit(lambda: execute_workflow_task.delay(org_id_str, exec_id_str))
        return execution
