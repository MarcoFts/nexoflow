"""Serializers DRF para aprobaciones humanas y notificaciones."""

from rest_framework import serializers

from apps.notifications.models import ApprovalRequest, Notification


class ApprovalRequestSerializer(serializers.ModelSerializer):
    """Serializer de lectura de solicitudes de aprobación."""

    execution_id = serializers.UUIDField(source="execution.id", read_only=True)
    execution_status = serializers.CharField(source="execution.status", read_only=True)
    decided_by_email = serializers.EmailField(source="decided_by.email", read_only=True)

    class Meta:
        model = ApprovalRequest
        fields = [
            "id",
            "execution_id",
            "execution_status",
            "workflow_name",
            "node_id",
            "required_role",
            "required_approvals",
            "decisions_json",
            "escalation_role",
            "escalate_after_hours",
            "escalated_at",
            "instructions",
            "status",
            "expires_at",
            "decided_by_email",
            "decided_at",
            "decision_comment",
            "created_at",
        ]


class ApprovalDecisionSerializer(serializers.Serializer):
    """Valida la decisión humana sobre una solicitud pendiente."""

    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    comment = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class SignedApprovalCreateSerializer(serializers.Serializer):
    """Valida la emisión de un enlace firmado de aprobación para un usuario."""

    intended_user_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    ttl_hours = serializers.IntegerField(default=24, min_value=1, max_value=168)


class SignedApprovalDecisionSerializer(serializers.Serializer):
    """Valida la confirmación explícita vía POST desde un enlace firmado."""

    token = serializers.CharField(min_length=16, max_length=256)
    decision = serializers.ChoiceField(choices=["approved", "rejected"])
    comment = serializers.CharField(required=False, allow_blank=True, default="", max_length=1000)


class NotificationSerializer(serializers.ModelSerializer):
    """Serializer de notificaciones por organización."""

    class Meta:
        model = Notification
        fields = [
            "id",
            "category",
            "title",
            "message",
            "resource_type",
            "resource_id",
            "is_read",
            "read_at",
            "created_at",
        ]
