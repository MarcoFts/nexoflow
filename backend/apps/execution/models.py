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


class ExecutionMode(models.TextChoices):
    """Origen o modalidad de ejecución de un workflow."""

    LIVE = "live", "Live"
    REPLAY = "replay", "Replay"
    SCHEDULE = "schedule", "Schedule"
    DLQ_REPLAY = "dlq_replay", "DLQ Replay"
    SHADOW = "shadow", "Shadow"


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
    execution_mode = models.CharField(
        max_length=24,
        choices=ExecutionMode.choices,
        default=ExecutionMode.LIVE,
        db_index=True,
    )
    parent_execution = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="child_executions",
    )
    shadow_source_execution = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shadow_executions",
    )
    resumed_from_node_id = models.CharField(max_length=120, blank=True, default="")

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


class DeadLetterSource(models.TextChoices):
    """Origen de un evento capturado en la Dead-Letter Queue."""

    WORKFLOW_EXECUTION = "workflow_execution", "Workflow Execution"
    WEBHOOK_INBOUND = "webhook_inbound", "Webhook Inbound"
    SCHEDULE = "schedule", "Schedule"


class DeadLetterStatus(models.TextChoices):
    """Estado de resolución de un evento en la Dead-Letter Queue."""

    PENDING = "pending", "Pendiente"
    REPLAYED = "replayed", "Re-inyectado"
    DISCARDED = "discarded", "Descartado"


class DeadLetterEvent(OrganizationScopedModel):
    """Registro de fallos recuperables para inspección y re-inyección segura."""

    source_type = models.CharField(
        max_length=32,
        choices=DeadLetterSource.choices,
        default=DeadLetterSource.WORKFLOW_EXECUTION,
        db_index=True,
    )
    workflow = models.ForeignKey(
        "workflows.Workflow",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dead_letter_events",
    )
    execution = models.ForeignKey(
        WorkflowExecution,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dead_letter_events",
    )
    replayed_execution = models.ForeignKey(
        WorkflowExecution,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dlq_replayed_from",
    )
    payload_json = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=64, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    attempt_count = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(
        max_length=20,
        choices=DeadLetterStatus.choices,
        default=DeadLetterStatus.PENDING,
        db_index=True,
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resolved_dead_letters",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "status", "-created_at"],
                name="idx_dlq_org_status_created",
            )
        ]

    def __str__(self) -> str:
        return f"DLQ {self.source_type} [{self.status}]"
