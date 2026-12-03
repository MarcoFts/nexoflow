"""Servicios multi-tenant del motor de limpieza y calidad de datos."""

import secrets
from typing import Any

from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_event
from apps.core.logging import redact_value
from apps.core.tenancy import tenant_transaction
from apps.data_engine.models import DataPipeline, DataPipelineRun
from apps.data_engine.processor import run_data_pipeline_records, validate_pipeline_spec


def create_data_pipeline(
    *,
    organization,
    actor,
    name: str,
    description: str = "",
    rules_json: list[dict[str, Any]] | None = None,
    quality_checks_json: list[dict[str, Any]] | None = None,
) -> DataPipeline:
    """Crea un pipeline declarativo validado dentro de contexto RLS."""
    rules = rules_json or []
    checks = quality_checks_json or []
    try:
        validate_pipeline_spec(rules, checks)
    except ValueError as exc:
        raise ValidationError({"pipeline": str(exc)}) from exc

    with tenant_transaction(organization.id):
        base_slug = slugify(name)[:100] or f"pipeline-{secrets.token_hex(4)}"
        slug = base_slug
        if DataPipeline.objects.for_organization(organization.id).filter(slug=slug).exists():
            slug = f"{base_slug[:90]}-{secrets.token_hex(4)}"

        pipeline = DataPipeline.objects.create(
            organization=organization,
            name=name.strip(),
            slug=slug,
            description=description.strip(),
            rules_json=rules,
            quality_checks_json=checks,
            created_by=actor,
        )
        record_audit_event(
            "data_pipeline.created",
            organization=organization,
            actor=actor,
            resource_type="data_pipeline",
            resource_id=str(pipeline.id),
            metadata={"rules_count": len(rules), "checks_count": len(checks)},
        )
        return pipeline


def delete_data_pipeline(*, organization, pipeline: DataPipeline, actor) -> None:
    """Elimina un pipeline de datos registrando auditoría."""
    with tenant_transaction(organization.id):
        pid = str(pipeline.id)
        pipeline.delete()
        record_audit_event(
            "data_pipeline.deleted",
            organization=organization,
            actor=actor,
            resource_type="data_pipeline",
            resource_id=pid,
        )


def execute_data_pipeline(
    *,
    organization,
    pipeline: DataPipeline,
    actor,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Ejecuta un pipeline sobre un lote de registros y persiste su DataPipelineRun."""
    result = run_data_pipeline_records(
        records=records,
        rules=pipeline.rules_json,
        quality_checks=pipeline.quality_checks_json,
    )
    with tenant_transaction(organization.id):
        run = DataPipelineRun.objects.create(
            organization=organization,
            pipeline=pipeline,
            records_in=result["records_in"],
            records_valid=result["records_valid"],
            records_invalid=result["records_invalid"],
            quality_score=result["quality_score"],
            summary_json=redact_value({"issues": result["issues"][:20]}),
            executed_by=actor,
        )
        record_audit_event(
            "data_pipeline.executed",
            organization=organization,
            actor=actor,
            resource_type="data_pipeline",
            resource_id=str(pipeline.id),
            metadata={
                "run_id": str(run.id),
                "quality_score": str(result["quality_score"]),
            },
        )
    return {
        "run_id": str(run.id),
        "records_in": result["records_in"],
        "records_valid": result["records_valid"],
        "records_invalid": result["records_invalid"],
        "quality_score": str(result["quality_score"]),
        "normalized_records": result["normalized_records"],
        "issues": result["issues"],
    }


def execute_pipeline_for_record(
    *,
    organization_id: str,
    pipeline_id: str,
    record: dict[str, Any],
) -> dict[str, Any]:
    """Interfaz pública consumida por el nodo Transform Data del Execution Engine."""
    pipeline = (
        DataPipeline.objects.for_organization(organization_id)
        .filter(id=pipeline_id, is_active=True)
        .first()
    )
    if pipeline is None:
        raise RuntimeError("El DataPipeline configurado no existe o está inactivo.")

    result = execute_data_pipeline(
        organization=pipeline.organization,
        pipeline=pipeline,
        actor=None,
        records=[record],
    )
    normalized = result["normalized_records"][0] if result["normalized_records"] else {}
    return {
        "transformed": normalized,
        "quality_score": result["quality_score"],
        "issues": result["issues"],
    }
