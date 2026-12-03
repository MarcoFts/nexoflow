"""Servicios de negocio para workflows, versionado inmutable y validación."""

from typing import Any

from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.tenancy import tenant_transaction
from apps.workflows.cron import compute_next_run, validate_cron_expression, validate_timezone
from apps.workflows.models import (
    Workflow,
    WorkflowSchedule,
    WorkflowStatus,
    WorkflowTestCase,
    WorkflowTestRun,
    WorkflowVersion,
)
from apps.workflows.validator import validate_workflow_definition


def default_workflow_definition() -> dict[str, Any]:
    """Genera un grafo inicial válido Trigger -> End para nuevos workflows."""
    return {
        "variables": [],
        "nodes": [
            {
                "id": "trigger-1",
                "type": "trigger",
                "label": "Inicio manual",
                "position": {"x": 100, "y": 140},
                "config": {"trigger_mode": "manual", "description": ""},
            },
            {
                "id": "end-1",
                "type": "end",
                "label": "Fin del flujo",
                "position": {"x": 460, "y": 140},
                "config": {"final_status": "completed"},
            },
        ],
        "edges": [
            {
                "id": "edge-trigger-1-end-1",
                "source": "trigger-1",
                "target": "end-1",
                "label": "",
            }
        ],
    }


def create_workflow(
    *,
    organization,
    actor,
    name: str,
    slug: str | None = None,
    description: str = "",
    definition: dict[str, Any] | None = None,
) -> tuple[Workflow, WorkflowVersion]:
    """Crea un workflow y su versión inicial v1 dentro de contexto RLS."""
    clean_name = name.strip()
    resolved_slug = slugify(slug or clean_name)
    if not resolved_slug:
        raise ValidationError({"slug": "El slug del workflow no puede estar vacío."})

    graph = definition or default_workflow_definition()
    validation = validate_workflow_definition(graph)

    with tenant_transaction(organization.id):
        if Workflow.objects.for_organization(organization.id).filter(slug=resolved_slug).exists():
            raise ValidationError(
                {"slug": "Ya existe un workflow con este slug en la organización."}
            )

        workflow = Workflow.objects.create(
            organization=organization,
            name=clean_name,
            slug=resolved_slug,
            description=description.strip(),
            status=WorkflowStatus.DRAFT,
            current_version_number=1,
            created_by=actor,
            updated_by=actor,
        )
        version = WorkflowVersion.objects.create(
            organization=organization,
            workflow=workflow,
            version_number=1,
            definition_json=graph,
            changelog="Versión inicial",
            is_valid=validation["is_valid"],
            validation_errors=validation["errors"],
            created_by=actor,
        )
        record_audit_event(
            "workflow.created",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(workflow.id),
            metadata={"slug": workflow.slug, "version": 1},
        )
        return workflow, version


def create_workflow_version(
    *,
    organization,
    workflow: Workflow,
    actor,
    definition: dict[str, Any],
    changelog: str = "",
) -> tuple[WorkflowVersion, dict[str, Any]]:
    """Crea una nueva versión inmutable validando el grafo DAG."""
    validation = validate_workflow_definition(definition)

    with tenant_transaction(organization.id):
        locked_wf = Workflow.objects.select_for_update().get(id=workflow.id)
        next_version = locked_wf.current_version_number + 1

        version = WorkflowVersion.objects.create(
            organization=organization,
            workflow=locked_wf,
            version_number=next_version,
            definition_json=definition,
            changelog=changelog.strip() or f"Actualización v{next_version}",
            is_valid=validation["is_valid"],
            validation_errors=validation["errors"],
            created_by=actor,
        )
        locked_wf.current_version_number = next_version
        locked_wf.updated_by = actor
        locked_wf.save(update_fields=["current_version_number", "updated_by", "updated_at"])

        record_audit_event(
            "workflow.version.created",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(locked_wf.id),
            metadata={"version": next_version, "is_valid": validation["is_valid"]},
        )
        return version, validation


def update_workflow(*, organization, workflow: Workflow, actor, data: dict[str, Any]) -> Workflow:
    """Actualiza metadatos o estado del workflow exigiendo versión válida y tests si aplica."""
    with tenant_transaction(organization.id):
        effective_require_tests = bool(
            data.get(
                "require_passing_tests_to_activate", workflow.require_passing_tests_to_activate
            )
        )
        new_status = data.get("status")
        if new_status == WorkflowStatus.ACTIVE:
            latest = workflow.versions.order_by("-version_number").first()
            if latest is None or not latest.is_valid:
                raise ValidationError(
                    {
                        "status": (
                            "No es posible activar un workflow cuya última versión tiene "
                            "errores de validación."
                        )
                    }
                )
            if effective_require_tests:
                active_cases = list(
                    WorkflowTestCase.objects.for_organization(organization.id)
                    .filter(workflow=workflow, is_active=True)
                    .values_list("id", flat=True)
                )
                if not active_cases:
                    raise ValidationError(
                        {
                            "status": (
                                "No es posible activar el workflow: requiere al menos un caso de "
                                "prueba activo aprobado sobre la última versión."
                            )
                        }
                    )
                for case_id in active_cases:
                    latest_run = (
                        WorkflowTestRun.objects.for_organization(organization.id)
                        .filter(workflow=workflow, workflow_version=latest, test_case_id=case_id)
                        .order_by("-created_at")
                        .first()
                    )
                    if latest_run is None or not latest_run.passed:
                        raise ValidationError(
                            {
                                "status": (
                                    "No es posible activar el workflow: todos los casos de prueba "
                                    "activos deben aprobarse sobre la última versión."
                                )
                            }
                        )

        if "name" in data:
            workflow.name = data["name"].strip()
        if "description" in data:
            workflow.description = data["description"].strip()
        if "require_passing_tests_to_activate" in data:
            workflow.require_passing_tests_to_activate = bool(
                data["require_passing_tests_to_activate"]
            )
        if new_status:
            workflow.status = new_status
        workflow.updated_by = actor
        workflow.save(
            update_fields=[
                "name",
                "description",
                "require_passing_tests_to_activate",
                "status",
                "updated_by",
                "updated_at",
            ]
        )

        record_audit_event(
            "workflow.updated",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(workflow.id),
            metadata={"status": workflow.status},
        )
        return workflow


def archive_workflow(*, organization, workflow: Workflow, actor) -> Workflow:
    """Archiva el workflow de forma segura sin eliminar su historial de versiones."""
    return update_workflow(
        organization=organization,
        workflow=workflow,
        actor=actor,
        data={"status": WorkflowStatus.ARCHIVED},
    )


def create_workflow_schedule(
    *,
    organization,
    workflow: Workflow,
    actor,
    name: str,
    cron_expression: str,
    timezone_name: str = "UTC",
    trigger_payload: dict[str, Any] | None = None,
    is_active: bool = True,
) -> WorkflowSchedule:
    """Crea una programación cron validada dentro de contexto RLS."""
    try:
        normalized_cron = validate_cron_expression(cron_expression)
        validate_timezone(timezone_name)
        next_run = compute_next_run(normalized_cron, timezone_name)
    except ValueError as exc:
        raise ValidationError({"schedule": str(exc)}) from exc

    with tenant_transaction(organization.id):
        schedule = WorkflowSchedule.objects.create(
            organization=organization,
            workflow=workflow,
            name=name.strip(),
            cron_expression=normalized_cron,
            timezone_name=timezone_name.strip() or "UTC",
            trigger_payload=redact_value(trigger_payload or {}),
            is_active=is_active,
            next_run_at=next_run,
            created_by=actor,
        )
        record_audit_event(
            "workflow.schedule.created",
            organization=organization,
            actor=actor,
            resource_type="workflow_schedule",
            resource_id=str(schedule.id),
            metadata={"workflow_id": str(workflow.id), "cron": normalized_cron},
        )
        return schedule


def update_workflow_schedule(
    *,
    organization,
    schedule: WorkflowSchedule,
    actor,
    data: dict[str, Any],
) -> WorkflowSchedule:
    """Actualiza una programación cron y recalcula su próxima ejecución."""
    cron_expr = data.get("cron_expression", schedule.cron_expression)
    tz_name = data.get("timezone_name", schedule.timezone_name)
    try:
        normalized_cron = validate_cron_expression(cron_expr)
        validate_timezone(tz_name)
        next_run = compute_next_run(normalized_cron, tz_name)
    except ValueError as exc:
        raise ValidationError({"schedule": str(exc)}) from exc

    with tenant_transaction(organization.id):
        if "name" in data:
            schedule.name = data["name"].strip()
        schedule.cron_expression = normalized_cron
        schedule.timezone_name = tz_name.strip() or "UTC"
        if "trigger_payload" in data:
            schedule.trigger_payload = redact_value(data["trigger_payload"] or {})
        if "is_active" in data:
            schedule.is_active = bool(data["is_active"])
        schedule.next_run_at = next_run
        schedule.save(
            update_fields=[
                "name",
                "cron_expression",
                "timezone_name",
                "trigger_payload",
                "is_active",
                "next_run_at",
                "updated_at",
            ]
        )
        record_audit_event(
            "workflow.schedule.updated",
            organization=organization,
            actor=actor,
            resource_type="workflow_schedule",
            resource_id=str(schedule.id),
            metadata={"is_active": schedule.is_active, "cron": normalized_cron},
        )
        return schedule


def delete_workflow_schedule(
    *,
    organization,
    schedule: WorkflowSchedule,
    actor,
) -> None:
    """Elimina una programación cron registrando auditoría."""
    with tenant_transaction(organization.id):
        sid = str(schedule.id)
        schedule.delete()
        record_audit_event(
            "workflow.schedule.deleted",
            organization=organization,
            actor=actor,
            resource_type="workflow_schedule",
            resource_id=sid,
        )


def configure_workflow_shadow(
    *,
    organization,
    workflow: Workflow,
    actor,
    shadow_version_id=None,
    shadow_sample_rate: int = 0,
) -> Workflow:
    """Asigna o desactiva la versión sombra y su tasa de muestreo porcentual."""
    with tenant_transaction(organization.id):
        shadow_ver = None
        if shadow_version_id is not None:
            shadow_ver = (
                WorkflowVersion.objects.for_organization(organization.id)
                .filter(workflow=workflow, id=shadow_version_id)
                .first()
            )
            if shadow_ver is None:
                raise ValidationError(
                    {"shadow_version_id": "La versión sombra no pertenece a este workflow."}
                )
            if not shadow_ver.is_valid:
                raise ValidationError(
                    {"shadow_version_id": "La versión sombra debe ser estructuralmente válida."}
                )

        workflow.shadow_version = shadow_ver
        workflow.shadow_sample_rate = shadow_sample_rate if shadow_ver is not None else 0
        workflow.updated_by = actor
        workflow.save(
            update_fields=["shadow_version", "shadow_sample_rate", "updated_by", "updated_at"]
        )
        record_audit_event(
            "workflow.shadow.configured",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(workflow.id),
            metadata={
                "shadow_version_id": str(shadow_ver.id) if shadow_ver else None,
                "shadow_sample_rate": workflow.shadow_sample_rate,
            },
        )
        return workflow


def get_workflow_shadow_report(*, organization, workflow: Workflow) -> dict[str, Any]:
    """Calcula métricas comparativas Live vs Shadow y diff de salidas JSON."""
    from apps.execution.models import ExecutionMode, ExecutionStatus, WorkflowExecution

    with tenant_transaction(organization.id):
        shadow_qs = (
            WorkflowExecution.objects.for_organization(organization.id)
            .select_related("shadow_source_execution", "workflow_version")
            .filter(
                workflow=workflow,
                execution_mode=ExecutionMode.SHADOW,
                shadow_source_execution__isnull=False,
            )
            .order_by("-created_at")[:25]
        )
        shadow_list = list(shadow_qs)

    pairs: list[dict[str, Any]] = []
    live_latencies: list[int] = []
    shadow_latencies: list[int] = []
    live_ok = 0
    shadow_ok = 0

    for sh in shadow_list:
        lv = sh.shadow_source_execution
        if lv is None:
            continue
        if lv.status == ExecutionStatus.COMPLETED:
            live_ok += 1
        if sh.status == ExecutionStatus.COMPLETED:
            shadow_ok += 1
        live_latencies.append(lv.duration_ms)
        shadow_latencies.append(sh.duration_ms)

        lv_out = lv.output_json or {}
        sh_out = sh.output_json or {}
        all_keys = sorted(set(lv_out.keys()) | set(sh_out.keys()))
        changed_keys = [k for k in all_keys if lv_out.get(k) != sh_out.get(k)]
        pairs.append(
            {
                "live_execution_id": str(lv.id),
                "shadow_execution_id": str(sh.id),
                "live_status": lv.status,
                "shadow_status": sh.status,
                "live_duration_ms": lv.duration_ms,
                "shadow_duration_ms": sh.duration_ms,
                "changed_keys": changed_keys,
                "live_output": lv_out,
                "shadow_output": sh_out,
                "created_at": sh.created_at.isoformat(),
            }
        )

    total = len(pairs)
    return {
        "shadow_version_id": str(workflow.shadow_version_id)
        if workflow.shadow_version_id
        else None,
        "shadow_sample_rate": workflow.shadow_sample_rate,
        "summary": {
            "total_pairs": total,
            "live_success_rate": round((live_ok * 100.0) / total, 1) if total else 0.0,
            "shadow_success_rate": round((shadow_ok * 100.0) / total, 1) if total else 0.0,
            "live_avg_duration_ms": int(round(sum(live_latencies) / total)) if total else 0,
            "shadow_avg_duration_ms": int(round(sum(shadow_latencies) / total)) if total else 0,
        },
        "pairs": pairs,
    }


def promote_workflow_shadow(*, organization, workflow: Workflow, actor) -> WorkflowVersion:
    """Promueve la versión sombra creando una nueva versión inmutable en producción."""
    if workflow.shadow_version is None:
        raise ValidationError({"shadow_version": "El workflow no tiene versión sombra asignada."})

    with tenant_transaction(organization.id):
        source_ver = workflow.shadow_version
        new_ver, validation = create_workflow_version(
            organization=organization,
            workflow=workflow,
            actor=actor,
            definition=source_ver.definition_json,
            changelog=f"Promoción desde Shadow v{source_ver.version_number}",
        )
        if not validation["is_valid"]:
            raise ValidationError({"shadow_version": "La versión sombra ya no es válida."})

        workflow.refresh_from_db()
        workflow.shadow_version = None
        workflow.shadow_sample_rate = 0
        workflow.updated_by = actor
        workflow.save(
            update_fields=["shadow_version", "shadow_sample_rate", "updated_by", "updated_at"]
        )
        record_audit_event(
            "workflow.shadow.promoted",
            organization=organization,
            actor=actor,
            resource_type="workflow",
            resource_id=str(workflow.id),
            metadata={"promoted_version_number": new_ver.version_number},
        )
        return new_ver
