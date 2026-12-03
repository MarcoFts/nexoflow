"""Servicios de negocio para workflows, versionado inmutable y validación."""

from typing import Any

from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.tenancy import tenant_transaction
from apps.workflows.cron import compute_next_run, validate_cron_expression, validate_timezone
from apps.workflows.models import Workflow, WorkflowSchedule, WorkflowStatus, WorkflowVersion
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
    """Actualiza metadatos o estado del workflow exigiendo versión válida para activar."""
    with tenant_transaction(organization.id):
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

        if "name" in data:
            workflow.name = data["name"].strip()
        if "description" in data:
            workflow.description = data["description"].strip()
        if new_status:
            workflow.status = new_status
        workflow.updated_by = actor
        workflow.save(update_fields=["name", "description", "status", "updated_by", "updated_at"])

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
