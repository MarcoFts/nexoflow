"""Definición oficial de roles y permisos RBAC de NexoFlow (6 roles)."""

from django.db import models


class OrganizationRole(models.TextChoices):
    """Roles por organización (complementados por Platform Admin a nivel de usuario)."""

    OWNER = "owner", "Organization Owner"
    ADMIN = "admin", "Organization Admin"
    DEVELOPER = "developer", "Workflow Developer"
    OPERATOR = "operator", "Operator"
    VIEWER = "viewer", "Viewer"


ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "org:read",
        "org:update",
        "org:manage_members",
        "org:assign_owner",
        "workflows:read",
        "workflows:write",
        "workflows:execute",
        "integrations:read",
        "integrations:manage",
        "approvals:decide",
        "audit:read",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    OrganizationRole.OWNER: ALL_PERMISSIONS,
    OrganizationRole.ADMIN: frozenset(
        {
            "org:read",
            "org:update",
            "org:manage_members",
            "workflows:read",
            "workflows:write",
            "workflows:execute",
            "integrations:read",
            "integrations:manage",
            "approvals:decide",
            "audit:read",
        }
    ),
    OrganizationRole.DEVELOPER: frozenset(
        {
            "org:read",
            "workflows:read",
            "workflows:write",
            "workflows:execute",
            "integrations:read",
            "integrations:manage",
        }
    ),
    OrganizationRole.OPERATOR: frozenset(
        {
            "org:read",
            "workflows:read",
            "workflows:execute",
            "approvals:decide",
        }
    ),
    OrganizationRole.VIEWER: frozenset(
        {
            "org:read",
            "workflows:read",
        }
    ),
}


def has_permission(user, membership, permission: str) -> bool:
    """Evalúa en backend si el usuario o su membresía poseen el permiso solicitado."""
    if not user or not user.is_authenticated or not user.is_active:
        return False

    # Rol #1: Platform Admin tiene acceso administrativo transversal
    if getattr(user, "is_platform_admin", False):
        return permission in ALL_PERMISSIONS

    if membership is None or not membership.is_active:
        return False

    return permission in ROLE_PERMISSIONS.get(membership.role, frozenset())
