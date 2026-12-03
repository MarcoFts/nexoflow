"""Serializadores del módulo de workflows y versiones."""

from rest_framework import serializers

from apps.workflows.models import Workflow, WorkflowStatus, WorkflowVersion


class WorkflowVersionSerializer(serializers.ModelSerializer):
    """Serializa una versión inmutable de workflow."""

    created_by_email = serializers.EmailField(
        source="created_by.email",
        read_only=True,
        default=None,
    )

    class Meta:
        model = WorkflowVersion
        fields = [
            "id",
            "version_number",
            "definition_json",
            "changelog",
            "is_valid",
            "validation_errors",
            "created_by_email",
            "created_at",
        ]
        read_only_fields = fields


class WorkflowSerializer(serializers.ModelSerializer):
    """Serializa los metadatos de un workflow."""

    class Meta:
        model = Workflow
        fields = [
            "id",
            "organization_id",
            "name",
            "slug",
            "description",
            "status",
            "current_version_number",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class WorkflowCreateSerializer(serializers.Serializer):
    """Valida la creación de un workflow."""

    name = serializers.CharField(min_length=2, max_length=150)
    slug = serializers.SlugField(max_length=100, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    definition = serializers.JSONField(required=False)


class WorkflowUpdateSerializer(serializers.Serializer):
    """Valida actualización parcial de metadatos o estado de un workflow."""

    name = serializers.CharField(min_length=2, max_length=150, required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=WorkflowStatus.choices, required=False)


class WorkflowVersionCreateSerializer(serializers.Serializer):
    """Valida la creación de una nueva versión inmutable."""

    definition = serializers.JSONField()
    changelog = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class WorkflowValidateSerializer(serializers.Serializer):
    """Valida una definición de grafo enviada para verificación previa."""

    definition = serializers.JSONField()
