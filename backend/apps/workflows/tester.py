"""Motor sandbox de pruebas unitarias para workflows (sin eval/exec ni efectos externos)."""

import time
from typing import Any

from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record_audit_event
from apps.core.metrics import inc_workflow_test_run
from apps.core.tenancy import tenant_transaction
from apps.execution.engine import apply_transform_data, evaluate_condition, resolve_path
from apps.workflows.models import Workflow, WorkflowTestCase, WorkflowTestRun, WorkflowVersion
from apps.workflows.node_schemas import NodeType
from apps.workflows.validator import validate_workflow_definition

ALLOWED_ASSERTION_OPERATORS: frozenset[str] = frozenset(
    {"eq", "neq", "contains", "gt", "gte", "lt", "lte", "exists", "not_exists"}
)


def validate_assertions(assertions: Any) -> list[dict[str, Any]]:
    """Valida que las aserciones declarativas usen operadores permitidos y estructura válida."""
    if assertions is None:
        return []
    if not isinstance(assertions, list):
        raise ValidationError({"assertions_json": "Las aserciones deben ser una lista JSON."})

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(assertions):
        if not isinstance(item, dict):
            raise ValidationError(
                {"assertions_json": f"La aserción #{idx + 1} debe ser un objeto."}
            )
        path = str(item.get("path", "")).strip()
        operator = str(item.get("operator", "")).strip()
        if not path:
            raise ValidationError({"assertions_json": f"La aserción #{idx + 1} requiere 'path'."})
        if operator not in ALLOWED_ASSERTION_OPERATORS:
            raise ValidationError(
                {"assertions_json": (f"Operador '{operator}' no permitido en aserción #{idx + 1}.")}
            )
        entry: dict[str, Any] = {"path": path, "operator": operator}
        if operator not in {"exists", "not_exists"}:
            entry["expected"] = item.get("expected")
        normalized.append(entry)
    return normalized


def evaluate_assertion(assertion: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    """Evalúa una aserción declarativa sobre el snapshot final de la ejecución sandbox."""
    path = str(assertion["path"])
    operator = str(assertion["operator"])
    expected = assertion.get("expected")
    actual = resolve_path(snapshot, path)

    passed = False
    if operator == "exists":
        passed = actual is not None
    elif operator == "not_exists":
        passed = actual is None
    elif operator == "eq":
        passed = actual == expected
    elif operator == "neq":
        passed = actual != expected
    elif operator == "contains":
        passed = actual is not None and str(expected) in str(actual)
    elif operator in {"gt", "gte", "lt", "lte"}:
        try:
            left_num = float(actual)  # type: ignore[arg-type]
            right_num = float(expected)  # type: ignore[arg-type]
            if operator == "gt":
                passed = left_num > right_num
            elif operator == "gte":
                passed = left_num >= right_num
            elif operator == "lt":
                passed = left_num < right_num
            else:
                passed = left_num <= right_num
        except (TypeError, ValueError):
            passed = False

    return {
        "path": path,
        "operator": operator,
        "expected": expected,
        "actual": actual,
        "passed": passed,
        "message": "OK"
        if passed
        else f"Esperado {path} {operator} {expected!r}, obtenido {actual!r}",
    }


def run_workflow_test_case(
    *,
    organization,
    workflow: Workflow,
    workflow_version: WorkflowVersion,
    test_case: WorkflowTestCase,
    actor,
) -> WorkflowTestRun:
    """Ejecuta un WorkflowTestCase en sandbox aislado sin llamadas externas reales."""
    started = time.monotonic()
    definition = workflow_version.definition_json
    validation = validate_workflow_definition(definition)
    if not validation["is_valid"]:
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        with tenant_transaction(organization.id):
            run = WorkflowTestRun.objects.create(
                organization=organization,
                workflow=workflow,
                workflow_version=workflow_version,
                test_case=test_case,
                passed=False,
                duration_ms=duration_ms,
                final_status="failed",
                assertions_results_json=[],
                node_outputs_json={},
                error_message="; ".join(validation["errors"]),
                triggered_by=actor,
            )
            inc_workflow_test_run(False)
            return run

    nodes_by_id = {str(n["id"]): n for n in definition.get("nodes", [])}
    outgoing: dict[str, list[dict[str, Any]]] = {nid: [] for nid in nodes_by_id}
    for edge in definition.get("edges", []):
        outgoing.setdefault(str(edge["source"]), []).append(edge)

    trigger_payload = dict(test_case.trigger_payload_json or {})
    node_mocks = dict(test_case.node_mocks_json or {})
    assertions = validate_assertions(test_case.assertions_json or [])

    context: dict[str, Any] = {
        "trigger": trigger_payload,
        "input": trigger_payload,
        "nodes": {},
    }
    node_outputs: dict[str, Any] = {}
    active_set = {
        nid for nid, node in nodes_by_id.items() if node.get("type") == NodeType.TRIGGER.value
    }

    final_status = "completed"
    error_message = ""
    last_output: dict[str, Any] = {}

    for node_id in validation["topological_order"]:
        if node_id not in active_set:
            continue
        node = nodes_by_id[node_id]
        node_type = NodeType(str(node["type"]))
        config = node.get("config") or {}
        branch: str | None = None

        if node_id in node_mocks:
            mock_val = node_mocks[node_id]
            if isinstance(mock_val, dict) and mock_val.get("__fail__"):
                final_status = "failed"
                error_message = str(mock_val.get("error", f"Fallo simulado en {node_id}"))
                break
            out_dict = dict(mock_val) if isinstance(mock_val, dict) else {"value": mock_val}
        elif node_type == NodeType.TRIGGER:
            out_dict = {"triggered": True, "payload": trigger_payload}
        elif node_type == NodeType.CONDITION:
            matched = evaluate_condition(config, context)
            branch = "true" if matched else "false"
            out_dict = {"matched": matched, "branch": branch}
        elif node_type == NodeType.TRANSFORM_DATA:
            out_dict = apply_transform_data(config, context)
        elif node_type == NodeType.END:
            final_status = str(config.get("final_status", "completed"))
            out_dict = {"final_status": final_status}
        else:
            # Simulación sandbox determinista para nodos HTTP, Webhook, Email, AI, Approval, etc.
            out_dict = {"sandbox": True, "node_type": node_type.value, "simulated": True}

        node_outputs[node_id] = out_dict
        context["nodes"][node_id] = out_dict
        if isinstance(out_dict.get("transformed"), dict):
            context.update(out_dict["transformed"])
        last_output = out_dict

        for edge in outgoing.get(node_id, []):
            edge_label = str(edge.get("label", "")).strip().lower()
            if branch is None or not edge_label or edge_label == branch:
                active_set.add(str(edge["target"]))

    snapshot = {
        "status": final_status,
        "output": last_output,
        "nodes": node_outputs,
        "context": context,
        "trigger": trigger_payload,
        "error": error_message,
    }
    assertion_results = [evaluate_assertion(a, snapshot) for a in assertions]
    expects_failure = any(a.get("path") == "status" for a in assertions)
    passed = all(r["passed"] for r in assertion_results) and (
        final_status != "failed" or expects_failure
    )
    duration_ms = max(0, int((time.monotonic() - started) * 1000))

    with tenant_transaction(organization.id):
        run = WorkflowTestRun.objects.create(
            organization=organization,
            workflow=workflow,
            workflow_version=workflow_version,
            test_case=test_case,
            passed=passed,
            duration_ms=duration_ms,
            final_status=final_status,
            assertions_results_json=assertion_results,
            node_outputs_json=node_outputs,
            error_message=error_message,
            triggered_by=actor,
        )
        inc_workflow_test_run(passed)
        record_audit_event(
            "workflow.test_run.executed",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(workflow.id),
            metadata={
                "test_case_id": str(test_case.id),
                "version_number": workflow_version.version_number,
                "passed": passed,
            },
        )
        return run


def run_workflow_test_suite(
    *,
    organization,
    workflow: Workflow,
    actor,
    version_id=None,
    test_case_id=None,
) -> dict[str, Any]:
    """Ejecuta un caso específico o toda la suite activa sobre la versión indicada."""
    with tenant_transaction(organization.id):
        if version_id:
            version = (
                WorkflowVersion.objects.for_organization(organization.id)
                .filter(workflow=workflow, id=version_id)
                .first()
            )
        else:
            version = (
                WorkflowVersion.objects.for_organization(organization.id)
                .filter(workflow=workflow)
                .order_by("-version_number")
                .first()
            )
        if version is None:
            raise NotFound("Versión de workflow no encontrada.")

        qs = WorkflowTestCase.objects.for_organization(organization.id).filter(
            workflow=workflow, is_active=True
        )
        if test_case_id:
            qs = qs.filter(id=test_case_id)
        cases = list(qs.order_by("created_at"))
        if not cases:
            raise ValidationError(
                {"tests": "No hay casos de prueba activos configurados para este workflow."}
            )

    runs = [
        run_workflow_test_case(
            organization=organization,
            workflow=workflow,
            workflow_version=version,
            test_case=case,
            actor=actor,
        )
        for case in cases
    ]
    passed_count = sum(1 for r in runs if r.passed)
    return {
        "workflow_version_id": str(version.id),
        "version_number": version.version_number,
        "all_passed": passed_count == len(runs),
        "total": len(runs),
        "passed_count": passed_count,
        "failed_count": len(runs) - passed_count,
        "runs": runs,
    }
