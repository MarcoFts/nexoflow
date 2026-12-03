"""Motor de ejecución DAG seguro, determinista e idempotente (sin eval/exec)."""

from typing import Any

from django.utils import timezone

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.metrics import adjust_dlq_pending, inc_workflow_execution, observe_node_duration
from apps.core.tenancy import tenant_transaction
from apps.execution.events import publish_execution_event
from apps.execution.models import (
    DeadLetterEvent,
    DeadLetterSource,
    DeadLetterStatus,
    ExecutionMode,
    ExecutionStatus,
    NodeExecution,
    WorkflowExecution,
)
from apps.integrations.connectors import (
    execute_http_request_node,
    execute_send_email_node,
    execute_webhook_node,
)
from apps.intelligence.services import execute_ai_processing_node
from apps.workflows.node_schemas import NodeType
from apps.workflows.validator import validate_workflow_definition


def resolve_path(context: dict[str, Any], path: str) -> Any:
    """Resuelve una ruta punteada segura sobre el diccionario de contexto."""
    if not path:
        return None
    current: Any = context
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def evaluate_condition(config: dict[str, Any], context: dict[str, Any]) -> bool:
    """Evalúa una condición declarativa con lista blanca de operadores."""
    left = resolve_path(context, str(config.get("left_path", "")))
    operator = str(config.get("operator", "eq"))
    right = config.get("right_value")

    if operator == "exists":
        return left is not None
    if operator == "eq":
        return left == right
    if operator == "neq":
        return left != right
    if operator == "contains":
        if left is None:
            return False
        return str(right) in str(left)
    if operator in {"gt", "gte", "lt", "lte"}:
        try:
            left_num = float(left)
            right_num = float(right)
        except (TypeError, ValueError):
            return False
        if operator == "gt":
            return left_num > right_num
        if operator == "gte":
            return left_num >= right_num
        if operator == "lt":
            return left_num < right_num
        return left_num <= right_num
    return False


def apply_transform_data(config: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Aplica mapeos declarativos seguros sobre el contexto sin ejecutar código."""
    transformed: dict[str, Any] = {}
    for mapping in config.get("mappings", []):
        source_path = str(mapping.get("source_path", ""))
        target_key = str(mapping.get("target_key", ""))
        operation = str(mapping.get("operation", "identity"))
        if not target_key:
            continue

        value = resolve_path(context, source_path)
        if value is None:
            transformed[target_key] = None
            continue

        if operation == "trim":
            transformed[target_key] = str(value).strip()
        elif operation == "lower":
            transformed[target_key] = str(value).lower()
        elif operation == "upper":
            transformed[target_key] = str(value).upper()
        elif operation == "to_string":
            transformed[target_key] = str(value)
        elif operation == "to_number":
            transformed[target_key] = float(value)
        else:
            transformed[target_key] = value
    return {"transformed": transformed}


def _execute_single_node(
    node: dict[str, Any],
    context: dict[str, Any],
    *,
    organization_id: str,
    is_shadow: bool = False,
) -> tuple[dict[str, Any], str | None]:
    """Ejecuta un nodo individual y retorna (output_json, rama_condicional_opcional)."""
    node_type = NodeType(str(node["type"]))
    config = node.get("config", {})

    if is_shadow:
        if node_type == NodeType.SEND_EMAIL:
            return {
                "dry_run": True,
                "would_send": {
                    "type": "email",
                    "to": config.get("to_template", ""),
                    "subject": config.get("subject_template", ""),
                },
            }, None
        if node_type == NodeType.WEBHOOK:
            return {
                "dry_run": True,
                "would_send": {
                    "type": "webhook",
                    "target_url": config.get("target_url", ""),
                },
            }, None
        if node_type == NodeType.HTTP_REQUEST:
            method = str(config.get("method", "GET")).upper()
            if method in {"POST", "PUT", "PATCH", "DELETE"}:
                return {
                    "dry_run": True,
                    "would_send": {
                        "type": "http_request",
                        "method": method,
                        "url": config.get("url", ""),
                    },
                }, None

    if node_type == NodeType.TRIGGER:
        return {
            "payload": context.get("trigger", {}),
            "triggered_at": timezone.now().isoformat(),
        }, None

    if node_type == NodeType.TRANSFORM_DATA:
        if config.get("pipeline_id"):
            from apps.data_engine.services import execute_pipeline_for_record

            trigger_rec = context.get("trigger", {})
            return (
                execute_pipeline_for_record(
                    organization_id=organization_id,
                    pipeline_id=str(config["pipeline_id"]),
                    record=trigger_rec if isinstance(trigger_rec, dict) else {},
                ),
                None,
            )
        return apply_transform_data(config, context), None

    if node_type == NodeType.CONDITION:
        matched = evaluate_condition(config, context)
        branch = "true" if matched else "false"
        return {"matched": matched, "branch": branch}, branch

    if node_type == NodeType.HTTP_REQUEST:
        return (
            execute_http_request_node(
                organization_id=organization_id,
                config=config,
                context=context,
            ),
            None,
        )

    if node_type == NodeType.WEBHOOK:
        return (
            execute_webhook_node(
                organization_id=organization_id,
                config=config,
                context=context,
            ),
            None,
        )

    if node_type == NodeType.SEND_EMAIL:
        return (
            execute_send_email_node(
                organization_id=organization_id,
                config=config,
                context=context,
            ),
            None,
        )

    if node_type == NodeType.AI_PROCESSING:
        return (
            execute_ai_processing_node(
                organization_id=organization_id,
                config=config,
                context=context,
            ),
            None,
        )

    if node_type == NodeType.DELAY:
        # En el motor base se registra la espera controlada sin bloquear el hilo de pruebas
        return {
            "resumed_at": timezone.now().isoformat(),
            "seconds": config.get("seconds", 60),
        }, None

    if node_type == NodeType.END:
        return {"final_status": config.get("final_status", "completed")}, None

    # Nodo AI Processing se implementa en Fase 7
    return {
        "simulated_phase6": True,
        "node_type": node_type.value,
        "config_keys": sorted(config),
    }, None


def _compute_active_nodes(
    nodes_by_id: dict[str, dict[str, Any]],
    edges: list[dict[str, Any]],
    topological_order: list[str],
) -> dict[str, list[dict[str, Any]]]:
    """Indexa las aristas salientes por nodo origen."""
    outgoing: dict[str, list[dict[str, Any]]] = {nid: [] for nid in nodes_by_id}
    for edge in edges:
        src = str(edge.get("source", ""))
        if src in outgoing:
            outgoing[src].append(edge)
    return outgoing


def run_workflow_execution(*, organization_id: str, execution_id: str) -> WorkflowExecution:
    """Ejecuta el grafo DAG de una WorkflowExecution dentro de contexto RLS."""
    with tenant_transaction(organization_id):
        execution = WorkflowExecution.objects.select_for_update().get(id=execution_id)

        if execution.status == ExecutionStatus.CANCELLED:
            return execution

        definition = execution.workflow_version.definition_json
        validation = validate_workflow_definition(definition)
        if not validation["is_valid"]:
            now = timezone.now()
            execution.status = ExecutionStatus.FAILED
            execution.error_message = "; ".join(validation["errors"])
            execution.finished_at = now
            execution.save(update_fields=["status", "error_message", "finished_at", "updated_at"])
            record_audit_event(
                "execution.failed",
                organization=execution.organization,
                actor=execution.triggered_by,
                resource_type="execution",
                resource_id=str(execution.id),
                metadata={"reason": "invalid_definition"},
            )
            return execution

        start_time = execution.started_at or timezone.now()
        execution.status = ExecutionStatus.RUNNING
        execution.started_at = start_time
        execution.error_message = ""
        execution.save(update_fields=["status", "started_at", "error_message", "updated_at"])
        publish_execution_event(
            organization_id=str(execution.organization_id),
            execution_id=str(execution.id),
            event_type="execution.started",
            payload={"execution_id": str(execution.id), "status": ExecutionStatus.RUNNING},
        )

        nodes_by_id = {str(n["id"]): n for n in definition.get("nodes", [])}
        edges = definition.get("edges", [])
        outgoing = _compute_active_nodes(nodes_by_id, edges, validation["topological_order"])

        context: dict[str, Any] = dict(execution.context_json or {})
        context.setdefault("trigger", execution.trigger_payload or {})
        context.setdefault("input", execution.trigger_payload or {})
        context.setdefault("nodes", {})

        active_set: set[str] = {
            nid for nid, node in nodes_by_id.items() if node.get("type") == NodeType.TRIGGER.value
        }

        final_status = ExecutionStatus.COMPLETED
        last_output: dict[str, Any] = {}
        current_node_exec: NodeExecution | None = None
        current_node_start = None

        try:
            for node_id in validation["topological_order"]:
                # Verificar cancelación segura antes de cada nodo
                execution.refresh_from_db(fields=["status"])
                if execution.status == ExecutionStatus.CANCELLED:
                    return execution

                if node_id not in active_set:
                    continue

                node = nodes_by_id[node_id]
                node_type = NodeType(str(node["type"]))
                node_exec, _ = NodeExecution.objects.get_or_create(
                    organization=execution.organization,
                    execution=execution,
                    node_id=node_id,
                    defaults={
                        "node_type": node_type.value,
                        "node_label": str(node.get("label", node_id))[:150],
                        "idempotency_key": f"{execution.id}:{node_id}",
                    },
                )

                # Idempotencia por nodo: no re-ejecutar nodos ya completados en reintentos
                if node_exec.status == ExecutionStatus.COMPLETED:
                    cached_out = dict(node_exec.output_json or {})
                    context["nodes"][node_id] = cached_out
                    if "transformed" in cached_out and isinstance(cached_out["transformed"], dict):
                        context.update(cached_out["transformed"])
                    last_output = cached_out
                    branch = cached_out.get("branch")
                    for edge in outgoing.get(node_id, []):
                        edge_label = str(edge.get("label", "")).strip().lower()
                        if branch is None or not edge_label or edge_label == branch:
                            active_set.add(str(edge["target"]))
                    continue

                node_start = timezone.now()
                current_node_exec = node_exec
                current_node_start = node_start
                node_exec.status = ExecutionStatus.RUNNING
                node_exec.attempt_count += 1
                node_exec.input_json = redact_value(
                    {"trigger": context.get("trigger", {}), "nodes": context.get("nodes", {})}
                )
                node_exec.started_at = node_start
                node_exec.error_message = ""
                node_exec.save(
                    update_fields=[
                        "status",
                        "attempt_count",
                        "input_json",
                        "started_at",
                        "error_message",
                        "updated_at",
                    ]
                )
                publish_execution_event(
                    organization_id=str(execution.organization_id),
                    execution_id=str(execution.id),
                    event_type="node.started",
                    payload={"node_id": node_id, "node_type": node_type.value, "status": "running"},
                )

                # Pausa controlada para aprobación humana sin bloquear el worker Celery
                is_shadow = execution.execution_mode == ExecutionMode.SHADOW
                if node_type == NodeType.APPROVAL and not is_shadow:
                    from apps.notifications.services import create_approval_request

                    approval_cfg = node.get("config", {})
                    required_role = str(approval_cfg.get("approver_role", "operator"))
                    instructions = str(approval_cfg.get("instructions", ""))
                    timeout_hours = int(approval_cfg.get("timeout_hours", 48))
                    required_approvals = int(approval_cfg.get("required_approvals", 1))
                    escalation_role = approval_cfg.get("escalation_role") or ""
                    escalate_after_hours = approval_cfg.get("escalate_after_hours")

                    approval_req = create_approval_request(
                        organization=execution.organization,
                        execution=execution,
                        node_execution=node_exec,
                        required_role=required_role,
                        instructions=instructions,
                        timeout_hours=timeout_hours,
                        required_approvals=required_approvals,
                        escalation_role=str(escalation_role),
                        escalate_after_hours=(
                            int(escalate_after_hours) if escalate_after_hours else None
                        ),
                    )
                    node_exec.status = ExecutionStatus.WAITING_APPROVAL
                    node_exec.output_json = {
                        "awaiting_role": required_role,
                        "approval_id": str(approval_req.id),
                    }
                    node_exec.save(update_fields=["status", "output_json", "updated_at"])

                    execution.status = ExecutionStatus.WAITING_APPROVAL
                    execution.context_json = redact_value(context)
                    execution.save(update_fields=["status", "context_json", "updated_at"])
                    record_audit_event(
                        "execution.waiting_approval",
                        organization=execution.organization,
                        actor=execution.triggered_by,
                        resource_type="execution",
                        resource_id=str(execution.id),
                        metadata={"node_id": node_id},
                    )
                    publish_execution_event(
                        organization_id=str(execution.organization_id),
                        execution_id=str(execution.id),
                        event_type="node.waiting_approval",
                        payload={
                            "node_id": node_id,
                            "status": ExecutionStatus.WAITING_APPROVAL,
                            "approval_id": str(approval_req.id),
                        },
                    )
                    publish_execution_event(
                        organization_id=str(execution.organization_id),
                        execution_id=str(execution.id),
                        event_type="execution.finished",
                        payload={"status": ExecutionStatus.WAITING_APPROVAL},
                    )
                    return execution

                if node_type == NodeType.APPROVAL and is_shadow:
                    approval_cfg = node.get("config", {})
                    raw_output, branch = (
                        {
                            "dry_run": True,
                            "would_require_approval": True,
                            "approver_role": str(approval_cfg.get("approver_role", "operator")),
                        },
                        None,
                    )
                else:
                    raw_output, branch = _execute_single_node(
                        node,
                        context,
                        organization_id=str(organization_id),
                        is_shadow=is_shadow,
                    )
                safe_output = redact_value(raw_output)

                node_end = timezone.now()
                node_exec.status = ExecutionStatus.COMPLETED
                node_exec.output_json = safe_output
                node_exec.finished_at = node_end
                node_exec.duration_ms = max(0, int((node_end - node_start).total_seconds() * 1000))
                observe_node_duration(node_type.value, node_exec.duration_ms / 1000.0)
                node_exec.save(
                    update_fields=[
                        "status",
                        "output_json",
                        "finished_at",
                        "duration_ms",
                        "updated_at",
                    ]
                )
                publish_execution_event(
                    organization_id=str(execution.organization_id),
                    execution_id=str(execution.id),
                    event_type="node.completed",
                    payload={
                        "node_id": node_id,
                        "status": ExecutionStatus.COMPLETED,
                        "duration_ms": node_exec.duration_ms,
                    },
                )
                current_node_exec = None

                context["nodes"][node_id] = safe_output
                if "transformed" in safe_output and isinstance(safe_output["transformed"], dict):
                    context.update(safe_output["transformed"])
                last_output = safe_output

                if node_type == NodeType.END and safe_output.get("final_status") == "cancelled":
                    final_status = ExecutionStatus.CANCELLED

                for edge in outgoing.get(node_id, []):
                    edge_label = str(edge.get("label", "")).strip().lower()
                    if branch is None or not edge_label or edge_label == branch:
                        active_set.add(str(edge["target"]))

            finished_at = timezone.now()
            execution.status = final_status
            execution.context_json = redact_value(context)
            execution.output_json = redact_value(last_output)
            execution.finished_at = finished_at
            execution.duration_ms = max(0, int((finished_at - start_time).total_seconds() * 1000))
            execution.save(
                update_fields=[
                    "status",
                    "context_json",
                    "output_json",
                    "finished_at",
                    "duration_ms",
                    "updated_at",
                ]
            )
            record_audit_event(
                f"execution.{final_status}",
                organization=execution.organization,
                actor=execution.triggered_by,
                resource_type="execution",
                resource_id=str(execution.id),
                metadata={"duration_ms": execution.duration_ms},
            )
            publish_execution_event(
                organization_id=str(execution.organization_id),
                execution_id=str(execution.id),
                event_type="execution.finished",
                payload={"status": str(final_status), "duration_ms": execution.duration_ms},
            )
            inc_workflow_execution(str(final_status))
            return execution
        except Exception as exc:
            finished_at = timezone.now()
            safe_err = str(redact_value(str(exc)))
            failed_node_id = ""
            if current_node_exec is not None:
                failed_node_id = current_node_exec.node_id
                current_node_exec.status = ExecutionStatus.FAILED
                current_node_exec.error_message = safe_err
                current_node_exec.finished_at = finished_at
                if current_node_start is not None:
                    current_node_exec.duration_ms = max(
                        0, int((finished_at - current_node_start).total_seconds() * 1000)
                    )
                current_node_exec.save(
                    update_fields=[
                        "status",
                        "error_message",
                        "finished_at",
                        "duration_ms",
                        "updated_at",
                    ]
                )
                publish_execution_event(
                    organization_id=str(execution.organization_id),
                    execution_id=str(execution.id),
                    event_type="node.failed",
                    payload={
                        "node_id": failed_node_id,
                        "status": ExecutionStatus.FAILED,
                        "error": safe_err,
                        "duration_ms": current_node_exec.duration_ms,
                    },
                )
            execution.status = ExecutionStatus.FAILED
            execution.error_message = safe_err
            execution.context_json = redact_value(context)
            execution.finished_at = finished_at
            execution.duration_ms = max(0, int((finished_at - start_time).total_seconds() * 1000))
            execution.save(
                update_fields=[
                    "status",
                    "error_message",
                    "context_json",
                    "finished_at",
                    "duration_ms",
                    "updated_at",
                ]
            )
            inc_workflow_execution(str(ExecutionStatus.FAILED))
            adjust_dlq_pending(1)
            DeadLetterEvent.objects.update_or_create(
                organization=execution.organization,
                execution=execution,
                status=DeadLetterStatus.PENDING,
                defaults={
                    "source_type": DeadLetterSource.WORKFLOW_EXECUTION,
                    "workflow": execution.workflow,
                    "payload_json": redact_value(execution.trigger_payload or {}),
                    "error_code": type(exc).__name__[:64],
                    "error_message": safe_err[:2000],
                    "attempt_count": execution.retry_count + 1,
                },
            )
            record_audit_event(
                "execution.failed",
                organization=execution.organization,
                actor=execution.triggered_by,
                resource_type="execution",
                resource_id=str(execution.id),
                metadata={"error": safe_err},
            )
            publish_execution_event(
                organization_id=str(execution.organization_id),
                execution_id=str(execution.id),
                event_type="execution.finished",
                payload={"status": ExecutionStatus.FAILED, "error": safe_err},
            )
            return execution
