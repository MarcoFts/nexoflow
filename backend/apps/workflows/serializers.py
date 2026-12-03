"""Serializadores del módulo de workflows y versiones."""

from rest_framework import serializers

from apps.workflows.models import (
    Workflow,
    WorkflowSchedule,
    WorkflowStatus,
    WorkflowTestCase,
    WorkflowTestRun,
    WorkflowVersion,
)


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
            "shadow_version_id",
            "shadow_sample_rate",
            "require_passing_tests_to_activate",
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
    require_passing_tests_to_activate = serializers.BooleanField(required=False)


class WorkflowVersionCreateSerializer(serializers.Serializer):
    """Valida la creación de una nueva versión inmutable."""

    definition = serializers.JSONField()
    changelog = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class WorkflowValidateSerializer(serializers.Serializer):
    """Valida una definición de grafo enviada para verificación previa."""

    definition = serializers.JSONField()


class WorkflowScheduleSerializer(serializers.ModelSerializer):
    """Serializa una programación cron multi-tenant de workflow."""

    workflow_name = serializers.CharField(source="workflow.name", read_only=True)

    class Meta:
        model = WorkflowSchedule
        fields = [
            "id",
            "workflow_id",
            "workflow_name",
            "name",
            "cron_expression",
            "timezone_name",
            "trigger_payload",
            "is_active",
            "next_run_at",
            "last_run_at",
            "last_execution_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "workflow_id",
            "workflow_name",
            "next_run_at",
            "last_run_at",
            "last_execution_id",
            "created_at",
            "updated_at",
        ]


class WorkflowScheduleCreateSerializer(serializers.Serializer):
    """Valida la creación de una programación cron."""

    name = serializers.CharField(min_length=2, max_length=120)
    cron_expression = serializers.CharField(max_length=100)
    timezone_name = serializers.CharField(max_length=64, required=False, default="UTC")
    trigger_payload = serializers.JSONField(required=False, default=dict)
    is_active = serializers.BooleanField(required=False, default=True)


class WorkflowScheduleUpdateSerializer(serializers.Serializer):
    """Valida la actualización parcial de una programación cron."""

    name = serializers.CharField(min_length=2, max_length=120, required=False)
    cron_expression = serializers.CharField(max_length=100, required=False)
    timezone_name = serializers.CharField(max_length=64, required=False)
    trigger_payload = serializers.JSONField(required=False)
    is_active = serializers.BooleanField(required=False)


class WorkflowShadowConfigSerializer(serializers.Serializer):
    """Valida la configuración de Shadow Mode y muestreo para un workflow."""

    shadow_version_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    shadow_sample_rate = serializers.IntegerField(min_value=0, max_value=100, default=0)


class WorkflowTestCaseSerializer(serializers.ModelSerializer):
    """Serializa un caso de prueba unitaria declarativo de workflow."""

    class Meta:
        model = WorkflowTestCase
        fields = [
            "id",
            "workflow_id",
            "name",
            "description",
            "trigger_payload_json",
            "node_mocks_json",
            "assertions_json",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class WorkflowTestCaseCreateSerializer(serializers.Serializer):
    """Valida la creación o actualización de un caso de prueba de workflow."""

    name = serializers.CharField(min_length=2, max_length=150)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    trigger_payload_json = serializers.JSONField(required=False, default=dict)
    node_mocks_json = serializers.JSONField(required=False, default=dict)
    assertions_json = serializers.JSONField(required=False, default=list)
    is_active = serializers.BooleanField(required=False, default=True)


class WorkflowTestRunSerializer(serializers.ModelSerializer):
    """Serializa el resultado de una ejecución sandbox de prueba."""

    test_case_name = serializers.CharField(source="test_case.name", read_only=True, default=None)
    version_number = serializers.IntegerField(
        source="workflow_version.version_number", read_only=True
    )

    class Meta:
        model = WorkflowTestRun
        fields = [
            "id",
            "workflow_id",
            "workflow_version_id",
            "version_number",
            "test_case_id",
            "test_case_name",
            "passed",
            "duration_ms",
            "final_status",
            "assertions_results_json",
            "node_outputs_json",
            "error_message",
            "created_at",
        ]
        read_only_fields = fields
