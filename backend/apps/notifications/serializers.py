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
