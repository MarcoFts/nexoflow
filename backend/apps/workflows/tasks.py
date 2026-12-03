"""Tareas periódicas de Celery Beat para el despacho cron multi-tenant."""

from celery import shared_task
from django.utils import timezone

from apps.core.tenancy import tenant_transaction
from apps.execution.models import DeadLetterSource, ExecutionMode
from apps.execution.services import record_dead_letter_event, start_workflow_execution
from apps.workflows.cron import compute_next_run
from apps.workflows.models import WorkflowSchedule, WorkflowStatus


@shared_task(name="workflows.dispatch_due_schedules")
def dispatch_due_schedules_task() -> int:
    """Despacha programaciones cron vencidas dentro del contexto RLS de cada organización."""
    now = timezone.now()
    due_org_ids = list(
        WorkflowSchedule.objects.filter(
            is_active=True,
            next_run_at__lte=now,
            workflow__status=WorkflowStatus.ACTIVE,
        )
        .values_list("organization_id", flat=True)
        .distinct()
    )

    dispatched_count = 0
    for org_id in due_org_ids:
        with tenant_transaction(org_id):
            due_schedules = list(
                WorkflowSchedule.objects.select_for_update(skip_locked=True)
                .select_related("organization", "workflow")
                .filter(
                    organization_id=org_id,
                    is_active=True,
                    next_run_at__lte=now,
                    workflow__status=WorkflowStatus.ACTIVE,
                )
            )
            for schedule in due_schedules:
                due_at = schedule.next_run_at
                try:
                    next_run = compute_next_run(
                        schedule.cron_expression,
                        schedule.timezone_name,
                        after=now,
                    )
                    execution, created = start_workflow_execution(
                        organization=schedule.organization,
                        workflow=schedule.workflow,
                        actor=None,
                        trigger_payload=schedule.trigger_payload or {},
                        idempotency_key=f"schedule:{schedule.id}:{int(due_at.timestamp())}",
                        execution_mode=ExecutionMode.SCHEDULE,
                    )
                    schedule.last_run_at = now
                    schedule.last_execution_id = execution.id
                    schedule.next_run_at = next_run
                    schedule.save(
                        update_fields=[
                            "last_run_at",
                            "last_execution_id",
                            "next_run_at",
                            "updated_at",
                        ]
                    )
                    if created:
                        dispatched_count += 1
                except Exception as exc:  # noqa: BLE001
                    record_dead_letter_event(
                        organization=schedule.organization,
                        source_type=DeadLetterSource.SCHEDULE,
                        workflow=schedule.workflow,
                        payload_json=schedule.trigger_payload or {},
                        error_code=type(exc).__name__[:64],
                        error_message=str(exc),
                    )
    return dispatched_count
