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

        required_permission = getattr(view, "required_permission", "org:read")
        api_key = getattr(request, "api_key", None)
        if api_key is not None:
            if str(api_key.organization_id) != str(org_id) or not api_key.organization.is_active:
                return False
            if required_permission not in set(api_key.scopes or []):
                return False
            allowed_wfs = [str(w) for w in (api_key.allowed_workflow_ids or []) if w]
            if allowed_wfs:
                target_wf = view.kwargs.get("workflow_id")
                if not target_wf and hasattr(request, "data") and isinstance(request.data, dict):
                    target_wf = request.data.get("workflow_id")
                if target_wf and str(target_wf) not in allowed_wfs:
                    return False
            request.organization = api_key.organization
            request.membership = None
            return True

        organization, membership = resolve_organization_and_membership(user, org_id)
        if not has_permission(user, membership, required_permission):
            return False

        request.organization = organization
        request.membership = membership
        return True
