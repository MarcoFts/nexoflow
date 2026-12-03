"""Modelos multi-tenant para pipelines declarativos y ejecuciones de calidad de datos."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.core.models import OrganizationScopedModel


class DataPipeline(OrganizationScopedModel):
    """Definición declarativa de reglas de normalización y calidad de datos."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120)
    description = models.TextField(blank=True, default="")
    rules_json = models.JSONField(default=list, blank=True)
    quality_checks_json = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_data_pipelines",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "slug"],
                name="uniq_datapipeline_slug_per_org",
            ),
        ]
        indexes = [
            models.Index(
                fields=["organization", "is_active"],
                name="idx_dp_org_active",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class DataPipelineRun(OrganizationScopedModel):
    """Registro de ejecución y puntaje de calidad de un lote procesado."""

    pipeline = models.ForeignKey(
        DataPipeline,
        on_delete=models.CASCADE,
        related_name="runs",
    )
    records_in = models.PositiveIntegerField(default=0)
    records_valid = models.PositiveIntegerField(default=0)
    records_invalid = models.PositiveIntegerField(default=0)
    quality_score = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("100.00"),
    )
    summary_json = models.JSONField(default=dict, blank=True)
    executed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="data_pipeline_runs",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["organization", "created_at"],
                name="idx_dprun_org_created",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.pipeline_id} ({self.quality_score}%)"
