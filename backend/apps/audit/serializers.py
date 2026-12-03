"""Serializadores de solo lectura para registros de auditoría."""

from rest_framework import serializers

from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    """Serializa un evento de auditoría sin exponer datos internos innecesarios."""

    actor_email = serializers.EmailField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "organization_id",
            "actor_id",
            "actor_email",
            "action",
            "resource_type",
            "resource_id",
            "correlation_id",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields
