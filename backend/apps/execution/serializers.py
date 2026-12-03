"""Serializadores del módulo Execution Engine."""

from rest_framework import serializers

from apps.execution.models import NodeExecution, WorkflowExecution


class NodeExecutionSerializer(serializers.ModelSerializer):
    """Serializa la trazabilidad individual de un nodo ejecutado."""

    class Meta:
        model = NodeExecution
        fields = [
            "id",
            "node_id",
            "node_type",
            "node_label",
            "status",
            "attempt_count",
            "input_json",
            "output_json",
            "error_message",
            "started_at",
            "finished_at",
            "duration_ms",
        ]
        read_only_fields = fields


class WorkflowExecutionSerializer(serializers.ModelSerializer):
    """Serializa una ejecución de workflow para listados."""

    workflow_name = serializers.CharField(source="workflow.name", read_only=True)
    version_number = serializers.IntegerField(
        source="workflow_version.version_number",
        read_only=True,
    )
    triggered_by_email = serializers.EmailField(
        source="triggered_by.email",
        read_only=True,
        default=None,
    )

    class Meta:
        model = WorkflowExecution
        fields = [
            "id",
            "workflow_id",
            "workflow_name",
            "version_number",
            "status",
            "idempotency_key",
            "error_message",
            "duration_ms",
            "retry_count",
            "max_retries",
            "triggered_by_email",
            "started_at",
            "finished_at",
            "created_at",
        ]
        read_only_fields = fields


class WorkflowExecutionDetailSerializer(WorkflowExecutionSerializer):
    """Serializa el detalle de una ejecución incluyendo sus nodos ejecutados."""

    node_executions = NodeExecutionSerializer(many=True, read_only=True)

    class Meta(WorkflowExecutionSerializer.Meta):
        fields = [
            *WorkflowExecutionSerializer.Meta.fields,
            "trigger_payload",
            "output_json",
            "node_executions",
        ]


class ExecuteWorkflowSerializer(serializers.Serializer):
    """Valida la petición de inicio de ejecución de un workflow."""

    trigger_payload = serializers.JSONField(required=False, default=dict)
    idempotency_key = serializers.CharField(
        max_length=128,
        required=False,
        allow_blank=True,
        default="",
    )
