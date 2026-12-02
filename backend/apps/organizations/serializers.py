"""Serializadores del módulo de organizaciones y membresías."""

from rest_framework import serializers

from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializa los datos públicos de una organización."""

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "is_active", "settings_json", "created_at", "updated_at"]
        read_only_fields = ["id", "is_active", "created_at", "updated_at"]


class OrganizationCreateSerializer(serializers.Serializer):
    """Valida la creación de una organización nueva."""

    name = serializers.CharField(min_length=2, max_length=150)
    slug = serializers.SlugField(max_length=80, required=False, allow_blank=True)


class OrganizationUpdateSerializer(serializers.Serializer):
    """Valida la actualización parcial de una organización."""

    name = serializers.CharField(min_length=2, max_length=150, required=False)
    settings_json = serializers.JSONField(required=False)


class MembershipSerializer(serializers.ModelSerializer):
    """Serializa una membresía de organización."""

    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user_id", "email", "full_name", "role", "is_active", "created_at"]
        read_only_fields = fields


class AddMemberSerializer(serializers.Serializer):
    """Valida la incorporación de un miembro existente por correo y rol."""

    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=OrganizationRole.choices)


class UpdateMemberRoleSerializer(serializers.Serializer):
    """Valida el cambio de rol de un miembro."""

    role = serializers.ChoiceField(choices=OrganizationRole.choices)
