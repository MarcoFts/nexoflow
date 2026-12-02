"""Servicios de negocio para organizaciones, membresías y auditoría multi-tenant."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.text import slugify
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole, has_permission

User = get_user_model()


def _ensure_not_last_owner(organization: Organization, target_membership: Membership) -> None:
    """Impide degradar o eliminar al último Organization Owner activo."""
    if target_membership.role != OrganizationRole.OWNER or not target_membership.is_active:
        return
    other_owners_exist = (
        Membership.objects.filter(
            organization=organization,
            role=OrganizationRole.OWNER,
            is_active=True,
        )
        .exclude(id=target_membership.id)
        .exists()
    )
    if not other_owners_exist:
        raise ValidationError(
            {"role": "La organización debe conservar al menos un Organization Owner activo."}
        )


def create_organization(
    *, actor, name: str, slug: str | None = None
) -> tuple[Organization, Membership]:
    """Crea una organización nueva y asigna al usuario creador como Organization Owner."""
    clean_name = name.strip()
    resolved_slug = slugify(slug or clean_name)
    if not resolved_slug:
        raise ValidationError({"slug": "El identificador slug no puede estar vacío."})

    if Organization.objects.filter(slug=resolved_slug).exists():
        raise ValidationError({"slug": "Ya existe una organización con este slug."})

    with transaction.atomic():
        org = Organization.objects.create(name=clean_name, slug=resolved_slug)
        membership = Membership.objects.create(
            organization=org,
            user=actor,
            role=OrganizationRole.OWNER,
            invited_by=actor,
        )
        with tenant_transaction(org.id):
            record_audit_event(
                "org.created",
                organization=org,
                actor=actor,
                resource_type="organization",
                resource_id=str(org.id),
                metadata={"slug": org.slug},
            )
        return org, membership


def update_organization(*, organization: Organization, actor, data: dict) -> Organization:
    """Actualiza atributos permitidos de la organización dentro de contexto RLS."""
    with tenant_transaction(organization.id):
        if "name" in data:
            organization.name = data["name"].strip()
        if "settings_json" in data:
            organization.settings_json = data["settings_json"]
        organization.save(update_fields=["name", "settings_json", "updated_at"])
        record_audit_event(
            "org.updated",
            organization=organization,
            actor=actor,
            resource_type="organization",
            resource_id=str(organization.id),
        )
        return organization


def add_member(
    *,
    organization: Organization,
    actor,
    actor_membership: Membership | None,
    email: str,
    role: str,
) -> Membership:
    """Agrega un usuario existente a la organización respetando jerarquía RBAC."""
    if role == OrganizationRole.OWNER and not has_permission(
        actor, actor_membership, "org:assign_owner"
    ):
        raise PermissionDenied("Solo un Owner o Platform Admin puede asignar el rol Owner.")

    target_user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if target_user is None:
        raise ValidationError({"email": "No existe un usuario activo con ese correo."})

    with tenant_transaction(organization.id):
        existing = Membership.objects.filter(organization=organization, user=target_user).first()
        if existing and existing.is_active:
            raise ValidationError({"email": "El usuario ya pertenece a esta organización."})

        if existing:
            existing.role = role
            existing.is_active = True
            existing.invited_by = actor
            existing.save(update_fields=["role", "is_active", "invited_by", "updated_at"])
            membership = existing
        else:
            membership = Membership.objects.create(
                organization=organization,
                user=target_user,
                role=role,
                invited_by=actor,
            )

        record_audit_event(
            "org.member.added",
            organization=organization,
            actor=actor,
            resource_type="membership",
            resource_id=str(membership.id),
            metadata={"target_user_id": str(target_user.id), "role": role},
        )
        return membership


def update_member_role(
    *,
    organization: Organization,
    actor,
    actor_membership: Membership | None,
    target_membership: Membership,
    new_role: str,
) -> Membership:
    """Actualiza el rol de un miembro validando protección de Owner."""
    if (
        target_membership.role == OrganizationRole.OWNER or new_role == OrganizationRole.OWNER
    ) and not has_permission(actor, actor_membership, "org:assign_owner"):
        raise PermissionDenied("Solo un Owner o Platform Admin puede modificar roles Owner.")

    with tenant_transaction(organization.id):
        if new_role != OrganizationRole.OWNER:
            _ensure_not_last_owner(organization, target_membership)

        old_role = target_membership.role
        target_membership.role = new_role
        target_membership.save(update_fields=["role", "updated_at"])

        record_audit_event(
            "org.member.role_updated",
            organization=organization,
            actor=actor,
            resource_type="membership",
            resource_id=str(target_membership.id),
            metadata={"old_role": old_role, "new_role": new_role},
        )
        return target_membership


def remove_member(
    *,
    organization: Organization,
    actor,
    actor_membership: Membership | None,
    target_membership: Membership,
) -> None:
    """Desactiva una membresía impidiendo dejar a la organización sin Owner."""
    if target_membership.role == OrganizationRole.OWNER and not has_permission(
        actor, actor_membership, "org:assign_owner"
    ):
        raise PermissionDenied("Solo un Owner o Platform Admin puede remover a otro Owner.")

    with tenant_transaction(organization.id):
        _ensure_not_last_owner(organization, target_membership)
        target_membership.is_active = False
        target_membership.save(update_fields=["is_active", "updated_at"])

        record_audit_event(
            "org.member.removed",
            organization=organization,
            actor=actor,
            resource_type="membership",
            resource_id=str(target_membership.id),
            metadata={"target_user_id": str(target_membership.user_id)},
        )
