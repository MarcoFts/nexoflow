"""Modelos de ejecuciones de workflows y trazabilidad por nodo."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class ExecutionStatus(models.TextChoices):
    """Estados oficiales de ejecución de workflows y nodos."""

    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    WAITING_APPROVAL = "waiting_approval", "Waiting Approval"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"
    CANCELLED = "cancelled", "Cancelled"


class WorkflowExecution(OrganizationScopedModel):
    """Instancia de ejecución de una versión inmutable de workflow."""

    workflow = models.ForeignKey(
        "workflows.Workflow",
        on_delete=models.CASCADE,
        related_name="executions",
        db_index=True,
    )
    workflow_version = models.ForeignKey(
        "workflows.WorkflowVersion",
        on_delete=models.PROTECT,
        related_name="executions",
        db_index=True,
    )
    status = models.CharField(
        max_length=24,
        choices=ExecutionStatus.choices,
        default=ExecutionStatus.PENDING,
    )
    idempotency_key = models.CharField(max_length=128)
    trigger_payload = models.JSONField(default=dict, blank=True)
    context_json = models.JSONField(default=dict, blank=True)
    output_json = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)

    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="triggered_executions",
    )
    celery_task_id = models.CharField(max_length=128, blank=True)
    max_retries = models.PositiveSmallIntegerField(default=3)
    retry_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "idempotency_key"],
                name="uq_execution_org_idempotency",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "-created_at"],
                name="idx_exec_org_created",
            ),
            models.Index(
                fields=["organization", "status", "-created_at"],
                name="idx_exec_org_status_created",
            ),
            models.Index(
                fields=["organization", "workflow", "-created_at"],
                name="idx_exec_org_wf_created",
            ),
        ]

    def __str__(self) -> str:
        return f"Execution {self.id} [{self.status}]"


class NodeExecution(OrganizationScopedModel):
    """Registro individual e idempotente de ejecución de un nodo dentro de una ejecución."""

    execution = models.ForeignKey(
        WorkflowExecution,
        on_delete=models.CASCADE,
        related_name="node_executions",
        db_index=True,
    )
    node_id = models.CharField(max_length=120)
    node_type = models.CharField(max_length=40)
    node_label = models.CharField(max_length=150, blank=True)
    status = models.CharField(
        max_length=24,
        choices=ExecutionStatus.choices,
        default=ExecutionStatus.PENDING,
    )
    idempotency_key = models.CharField(max_length=180)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    input_json = models.JSONField(default=dict, blank=True)
    output_json = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)

    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["execution", "node_id"],
                name="uq_node_execution_exec_node",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "execution", "created_at"],
                name="idx_node_exec_org_exec",
            )
        ]
