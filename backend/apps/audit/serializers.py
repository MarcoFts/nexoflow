"""Serializadores para registros de auditoría encadenados y configuración SIEM."""

from rest_framework import serializers

from apps.audit.models import AuditLog, SIEMExportConfig, SIEMFormat


class AuditLogSerializer(serializers.ModelSerializer):
    """Serializa un evento de auditoría incluyendo su sello criptográfico."""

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
            "sequence_number",
            "prev_hash",
            "entry_hash",
            "created_at",
        ]
        read_only_fields = fields


class SIEMExportConfigSerializer(serializers.ModelSerializer):
    """Serializa conectores SIEM sin exponer secretos de firma."""

    class Meta:
        model = SIEMExportConfig
        fields = [
            "id",
            "name",
            "endpoint_url",
            "siem_format",
            "is_active",
            "last_exported_at",
            "last_error",
            "created_at",
        ]
        read_only_fields = fields


class SIEMExportCreateSerializer(serializers.Serializer):
    """Valida la creación de un conector SIEM externo."""

    name = serializers.CharField(max_length=120)
    endpoint_url = serializers.URLField(max_length=500)
    signing_secret = serializers.CharField(min_length=8, max_length=256, write_only=True)
    siem_format = serializers.ChoiceField(choices=SIEMFormat.choices, default=SIEMFormat.JSON)
