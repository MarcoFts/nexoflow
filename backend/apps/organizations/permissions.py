"""Validación de contexto multi-tenant y permisos RBAC en DRF."""

import uuid

from rest_framework import permissions
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import has_permission


def resolve_organization_and_membership(
    user,
    org_id: uuid.UUID | str,
) -> tuple[Organization, Membership | None]:
    """Valida que la organización exista y que el usuario tenga acceso autorizado."""
    organization = Organization.objects.filter(id=org_id, is_active=True).first()
    if organization is None:
        raise NotFound("Organización no encontrada.")

    membership = (
        Membership.objects.select_related("organization", "user")
        .filter(organization=organization, user=user, is_active=True)
        .first()
    )

    if not getattr(user, "is_platform_admin", False) and membership is None:
        raise PermissionDenied("No tienes acceso a esta organización.")

    return organization, membership


class HasOrganizationPermission(permissions.BasePermission):
    """Permiso DRF obligatorio para endpoints acotados a una organización."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not user or not user.is_authenticated:
            return False

        org_id = view.kwargs.get("org_id")
        if not org_id:
            return False

        organization, membership = resolve_organization_and_membership(user, org_id)
        required_permission = getattr(view, "required_permission", "org:read")
        if not has_permission(user, membership, required_permission):
            return False

        request.organization = organization
        request.membership = membership
        return True
