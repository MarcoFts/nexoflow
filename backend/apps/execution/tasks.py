"""Tareas asíncronas de Celery para el Execution Engine de NexoFlow."""

from celery import shared_task

from apps.core.observability import trace_context
from apps.execution.engine import run_workflow_execution


@shared_task(
    bind=True,
    name="execution.execute_workflow",
    max_retries=3,
    acks_late=True,
    soft_time_limit=120,
    time_limit=180,
)
def execute_workflow_task(
    self,
    organization_id: str,
    execution_id: str,
    traceparent: str | None = None,
) -> str:
    """Ejecuta un workflow en el worker de Celery recibiendo únicamente UUIDs y traza W3C."""
    with trace_context(traceparent):
        execution = run_workflow_execution(
            organization_id=organization_id,
            execution_id=execution_id,
        )
        return str(execution.status)
