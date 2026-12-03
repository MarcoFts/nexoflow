"""Servicios de orquestación, idempotencia, cancelación y reintento de ejecuciones."""

import uuid
from collections import deque
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.metrics import adjust_dlq_pending
from apps.core.observability import get_traceparent
from apps.core.tenancy import tenant_transaction
from apps.execution.models import (
    DeadLetterEvent,
    DeadLetterSource,
    DeadLetterStatus,
    ExecutionMode,
    ExecutionStatus,
    NodeExecution,
    WorkflowExecution,
)
from apps.execution.tasks import execute_workflow_task
from apps.workflows.models import Workflow, WorkflowStatus


def start_workflow_execution(
    *,
    organization,
    workflow: Workflow,
    actor,
    trigger_payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    execution_mode: str = ExecutionMode.LIVE,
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
            execution_mode=execution_mode,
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
                "execution_mode": execution_mode,
            },
        )
        org_id_str = str(organization.id)
        exec_id_str = str(execution.id)
        active_traceparent = get_traceparent()
        transaction.on_commit(
            lambda: execute_workflow_task.delay(org_id_str, exec_id_str, active_traceparent)
        )

        # Si el workflow tiene Shadow Mode activo, lanzar ejecución en sombra muestreada
        if (
            execution_mode == ExecutionMode.LIVE
            and workflow.shadow_version_id is not None
            and workflow.shadow_sample_rate > 0
            and (execution.id.int % 100) < workflow.shadow_sample_rate
        ):
            shadow_exec = WorkflowExecution.objects.create(
                organization=organization,
                workflow=workflow,
                workflow_version=workflow.shadow_version,
                status=ExecutionStatus.PENDING,
                execution_mode=ExecutionMode.SHADOW,
                shadow_source_execution=execution,
                idempotency_key=f"shadow:{execution.id}",
                trigger_payload=safe_payload,
                triggered_by=actor,
            )
            shadow_id_str = str(shadow_exec.id)
            transaction.on_commit(
                lambda: execute_workflow_task.delay(org_id_str, shadow_id_str, active_traceparent)
            )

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


def _collect_downstream_nodes(edges: list[dict[str, Any]], start_node_id: str) -> set[str]:
    """Obtiene el conjunto de nodos alcanzables desde start_node_id (incluyéndolo)."""
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        src = str(edge.get("source", ""))
        tgt = str(edge.get("target", ""))
        if src and tgt:
            adjacency.setdefault(src, []).append(tgt)

    visited: set[str] = {start_node_id}
    queue = deque([start_node_id])
    while queue:
        current = queue.popleft()
        for nxt in adjacency.get(current, []):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return visited


def replay_execution_from_node(
    *,
    organization,
    execution: WorkflowExecution,
    node_id: str,
    actor,
    override_context: dict[str, Any] | None = None,
) -> WorkflowExecution:
    """Crea una nueva ejecución Replay preservando los ancestros completados."""
    allowed_statuses = {
        ExecutionStatus.FAILED,
        ExecutionStatus.COMPLETED,
        ExecutionStatus.CANCELLED,
    }
    if execution.status not in allowed_statuses:
        raise ValidationError(
            {"status": f"No se puede hacer replay de una ejecución en estado '{execution.status}'."}
        )

    definition = execution.workflow_version.definition_json or {}
    nodes = definition.get("nodes", [])
    nodes_by_id = {str(node["id"]): node for node in nodes}
    if node_id not in nodes_by_id:
        raise ValidationError({"node_id": f"El nodo '{node_id}' no existe en esta versión."})

    reexecute_set = _collect_downstream_nodes(definition.get("edges", []), node_id)
    merged_payload = dict(execution.trigger_payload or {})
    if override_context:
        if not isinstance(override_context, dict):
            raise ValidationError({"override_context": "Debe ser un objeto JSON clave/valor."})
        merged_payload.update(redact_value(override_context))

    with tenant_transaction(organization.id):
        replay_exec = WorkflowExecution.objects.create(
            organization=organization,
            workflow=execution.workflow,
            workflow_version=execution.workflow_version,
            status=ExecutionStatus.PENDING,
            execution_mode=ExecutionMode.REPLAY,
            parent_execution=execution,
            resumed_from_node_id=node_id,
            idempotency_key=f"replay:{execution.id}:{node_id}:{uuid.uuid4().hex[:8]}",
            trigger_payload=redact_value(merged_payload),
            triggered_by=actor,
        )

        # Copiar únicamente nodos completados que NO pertenecen al subgrafo a re-ejecutar
        completed_ancestors = execution.node_executions.filter(
            status=ExecutionStatus.COMPLETED
        ).exclude(node_id__in=reexecute_set)

        for src_node in completed_ancestors:
            NodeExecution.objects.create(
                organization=organization,
                execution=replay_exec,
                node_id=src_node.node_id,
                node_type=src_node.node_type,
                node_label=src_node.node_label,
                status=ExecutionStatus.COMPLETED,
                idempotency_key=f"{replay_exec.id}:{src_node.node_id}",
                attempt_count=src_node.attempt_count,
                input_json=src_node.input_json,
                output_json=src_node.output_json,
                started_at=src_node.started_at,
                finished_at=src_node.finished_at,
                duration_ms=src_node.duration_ms,
            )

        record_audit_event(
            "execution.replayed_from_node",
            organization=organization,
            actor=actor,
            resource_type="execution",
            resource_id=str(replay_exec.id),
            metadata={"parent_execution_id": str(execution.id), "node_id": node_id},
        )
        org_id_str = str(organization.id)
        exec_id_str = str(replay_exec.id)
        transaction.on_commit(lambda: execute_workflow_task.delay(org_id_str, exec_id_str))
        return replay_exec


def record_dead_letter_event(
    *,
    organization,
    source_type: str = DeadLetterSource.WORKFLOW_EXECUTION,
    workflow=None,
    execution=None,
    payload_json: dict[str, Any] | None = None,
    error_code: str = "",
    error_message: str = "",
) -> DeadLetterEvent:
    """Registra o actualiza un fallo recuperable en la Dead-Letter Queue."""
    safe_payload = redact_value(payload_json or {})
    safe_message = str(redact_value(error_message))[:2000]
    with tenant_transaction(organization.id):
        if execution is not None:
            existing = (
                DeadLetterEvent.objects.for_organization(organization.id)
                .filter(execution=execution, status=DeadLetterStatus.PENDING)
                .first()
            )
            if existing is not None:
                existing.attempt_count += 1
                existing.error_code = error_code[:64]
                existing.error_message = safe_message
                existing.payload_json = safe_payload
                existing.save(
                    update_fields=[
                        "attempt_count",
                        "error_code",
                        "error_message",
                        "payload_json",
                        "updated_at",
                    ]
                )
                return existing

        dlq = DeadLetterEvent.objects.create(
            organization=organization,
            source_type=source_type,
            workflow=workflow,
            execution=execution,
            payload_json=safe_payload,
            error_code=error_code[:64],
            error_message=safe_message,
            attempt_count=1,
            status=DeadLetterStatus.PENDING,
        )
        adjust_dlq_pending(1)
        return dlq


def replay_dead_letter_event(
    *,
    organization,
    event: DeadLetterEvent,
    actor,
) -> tuple[DeadLetterEvent, WorkflowExecution]:
    """Re-inyecta un evento DLQ pendiente como nueva ejecución DLQ_REPLAY."""
    if event.status != DeadLetterStatus.PENDING:
        raise ValidationError({"status": "Solo se pueden re-inyectar eventos DLQ pendientes."})
    if event.workflow is None:
        raise ValidationError({"workflow": "El evento DLQ no tiene un workflow asociado."})

    with tenant_transaction(organization.id):
        new_exec, _ = start_workflow_execution(
            organization=organization,
            workflow=event.workflow,
            actor=actor,
            trigger_payload=event.payload_json or {},
            idempotency_key=f"dlq:{event.id}:{uuid.uuid4().hex[:8]}",
            execution_mode=ExecutionMode.DLQ_REPLAY,
        )
        event.status = DeadLetterStatus.REPLAYED
        event.replayed_execution = new_exec
        event.resolved_by = actor
        event.resolved_at = timezone.now()
        event.save(
            update_fields=[
                "status",
                "replayed_execution",
                "resolved_by",
                "resolved_at",
                "updated_at",
            ]
        )
        adjust_dlq_pending(-1)
        record_audit_event(
            "dlq.replayed",
            organization=organization,
            actor=actor,
            resource_type="dead_letter_event",
            resource_id=str(event.id),
            metadata={"replayed_execution_id": str(new_exec.id)},
        )
        return event, new_exec


def bulk_replay_dead_letter_events(
    *,
    organization,
    event_ids: list[Any],
    actor,
) -> list[DeadLetterEvent]:
    """Re-inyecta en lote eventos DLQ pendientes pertenecientes a la organización."""
    replayed: list[DeadLetterEvent] = []
    with tenant_transaction(organization.id):
        events = list(
            DeadLetterEvent.objects.for_organization(organization.id)
            .select_related("workflow")
            .filter(id__in=event_ids, status=DeadLetterStatus.PENDING)
        )
        for event in events:
            if event.workflow is not None:
                updated_event, _ = replay_dead_letter_event(
                    organization=organization,
                    event=event,
                    actor=actor,
                )
                replayed.append(updated_event)
    return replayed


def discard_dead_letter_event(
    *,
    organization,
    event: DeadLetterEvent,
    actor,
) -> DeadLetterEvent:
    """Marca un evento DLQ pendiente como descartado manualmente."""
    if event.status != DeadLetterStatus.PENDING:
        raise ValidationError({"status": "Solo se pueden descartar eventos DLQ pendientes."})

    with tenant_transaction(organization.id):
        event.status = DeadLetterStatus.DISCARDED
        event.resolved_by = actor
        event.resolved_at = timezone.now()
        event.save(update_fields=["status", "resolved_by", "resolved_at", "updated_at"])
        adjust_dlq_pending(-1)
        record_audit_event(
            "dlq.discarded",
            organization=organization,
            actor=actor,
            resource_type="dead_letter_event",
            resource_id=str(event.id),
        )
        return event
