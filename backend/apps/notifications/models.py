"""Modelos multi-tenant para aprobaciones humanas y notificaciones del sistema."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class ApprovalStatus(models.TextChoices):
    """Estados posibles de una solicitud de aprobación humana."""

    PENDING = "pending", "Pendiente"
    APPROVED = "approved", "Aprobada"
    REJECTED = "rejected", "Rechazada"
    EXPIRED = "expired", "Expirada"
    CANCELLED = "cancelled", "Cancelada"


class NotificationCategory(models.TextChoices):
    """Categorías de notificaciones internas por organización."""

    APPROVAL = "approval", "Aprobación"
    EXECUTION = "execution", "Ejecución"
    SECURITY = "security", "Seguridad"
    SYSTEM = "system", "Sistema"


class ApprovalRequest(OrganizationScopedModel):
    """Solicitud de aprobación humana vinculada a una ejecución pausada."""

    execution = models.ForeignKey(
        "execution.WorkflowExecution",
        on_delete=models.CASCADE,
        related_name="approval_requests",
    )
    node_execution = models.ForeignKey(
        "execution.NodeExecution",
        on_delete=models.CASCADE,
        related_name="approval_requests",
    )
    workflow_name = models.CharField(max_length=150)
    node_id = models.CharField(max_length=120)
    required_role = models.CharField(max_length=24, default="operator")
    required_approvals = models.PositiveSmallIntegerField(default=1)
    decisions_json = models.JSONField(default=list, blank=True)
    escalation_role = models.CharField(max_length=24, blank=True, default="")
    escalate_after_hours = models.PositiveSmallIntegerField(null=True, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)
    require_step_up = models.BooleanField(default=False)
    instructions = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=24,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING,
        db_index=True,
    )
    expires_at = models.DateTimeField()
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="decided_approvals",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_comment = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "node_execution"],
                name="uniq_approval_per_node_exec",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "status"],
                name="idx_approval_org_status",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.workflow_name}:{self.node_id} ({self.status})"


class Notification(OrganizationScopedModel):
    """Notificación operativa o de gobernanza dentro de una organización."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notifications",
    )
    category = models.CharField(
        max_length=24,
        choices=NotificationCategory.choices,
        default=NotificationCategory.SYSTEM,
        db_index=True,
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    resource_type = models.CharField(max_length=64, blank=True, default="")
    resource_id = models.CharField(max_length=64, blank=True, default="")
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "is_read", "created_at"],
                name="idx_notif_org_read_created",
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.category}] {self.title}"


class SignedApprovalToken(OrganizationScopedModel):
    """Token HMAC de un solo uso para aprobar o rechazar sin abrir sesión previa."""

    approval = models.ForeignKey(
        ApprovalRequest,
        on_delete=models.CASCADE,
        related_name="signed_tokens",
    )
    intended_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="signed_approval_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "approval", "used_at"],
                name="idx_signed_app_org_app_used",
            ),
        ]

    def __str__(self) -> str:
        return f"SignedToken({self.approval_id}, used={self.used_at is not None})"
