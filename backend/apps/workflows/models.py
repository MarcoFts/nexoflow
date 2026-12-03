"""Modelos de definición de workflows y versiones inmutables aislados por tenant."""

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class WorkflowStatus(models.TextChoices):
    """Estados del ciclo de vida de un workflow."""

    DRAFT = "draft", "Borrador"
    ACTIVE = "active", "Activo"
    ARCHIVED = "archived", "Archivado"


class Workflow(OrganizationScopedModel):
    """Definición maestra de un proceso automatizable dentro de una organización."""

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=100)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=WorkflowStatus.choices,
        default=WorkflowStatus.DRAFT,
    )
    current_version_number = models.PositiveIntegerField(default=1)
    shadow_version = models.ForeignKey(
        "WorkflowVersion",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="shadow_workflows",
    )
    shadow_sample_rate = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_workflows",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="updated_workflows",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "slug"],
                name="uq_workflow_org_slug",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "status"], name="idx_workflow_org_status"),
            models.Index(fields=["organization", "-updated_at"], name="idx_workflow_org_updated"),
        ]

    def __str__(self) -> str:
        return f"{self.name} (v{self.current_version_number})"


class WorkflowVersion(OrganizationScopedModel):
    """Instantánea inmutable del grafo DAG y variables de un workflow."""

    workflow = models.ForeignKey(
        Workflow,
        on_delete=models.CASCADE,
        related_name="versions",
        db_index=True,
    )
    version_number = models.PositiveIntegerField()
    definition_json = models.JSONField()
    changelog = models.CharField(max_length=255, blank=True)
    is_valid = models.BooleanField(default=False)
    validation_errors = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_workflow_versions",
    )

    class Meta:
        ordering = ["-version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["workflow", "version_number"],
                name="uq_workflow_version_number",
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "workflow", "-version_number"],
                name="idx_wfversion_org_wf_ver",
            ),
        ]

    def save(self, *args, **kwargs):
        """Impide modificar una WorkflowVersion ya persistida para garantizar inmutabilidad."""
        if not self._state.adding:
            raise ValueError("WorkflowVersion es inmutable; crea una nueva versión en su lugar.")
        return super().save(*args, **kwargs)


class WorkflowSchedule(OrganizationScopedModel):
    """Programación cron multi-tenant para disparo automático de workflows activos."""

    workflow = models.ForeignKey(
        Workflow,
        on_delete=models.CASCADE,
        related_name="schedules",
        db_index=True,
    )
    name = models.CharField(max_length=120)
    cron_expression = models.CharField(max_length=100)
    timezone_name = models.CharField(max_length=64, default="UTC")
    trigger_payload = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    next_run_at = models.DateTimeField(db_index=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_execution_id = models.UUIDField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_workflow_schedules",
    )

    class Meta:
        ordering = ["next_run_at", "-created_at"]
        indexes = [
            models.Index(
                fields=["is_active", "next_run_at"],
                name="idx_wfsched_active_next",
            ),
            models.Index(
                fields=["organization", "workflow", "-created_at"],
                name="idx_wfsched_org_wf_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} [{self.cron_expression}]"
