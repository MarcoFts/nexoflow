"""Modelos base y managers multi-tenant para los módulos de NexoFlow."""

import uuid

from django.db import models


class TimestampedModel(models.Model):
    """Modelo abstracto base con identificador UUID y marcas temporales."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class OrganizationScopedQuerySet(models.QuerySet):
    """QuerySet con filtrado explícito por organización para defensa en profundidad."""

    def for_organization(self, organization_id: uuid.UUID | str) -> "OrganizationScopedQuerySet":
        """Filtra los registros pertenecientes a la organización indicada."""
        return self.filter(organization_id=organization_id)


class OrganizationScopedModel(TimestampedModel):
    """Modelo abstracto base para toda entidad aislada por organización."""

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
        db_index=True,
    )

    objects = OrganizationScopedQuerySet.as_manager()

    class Meta:
        abstract = True
