"""Pruebas de organizaciones, RBAC de 6 roles y aislamiento multiempresa anti-IDOR."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole


def _auth_client_for(user: User) -> APIClient:
    """Autentica un APIClient mediante login real para probar flujo completo."""
    client = APIClient()
    res = client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    token = res.json()["access_token"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.mark.django_db
def test_create_organization_assigns_owner_and_records_audit():
    """Crear una organización debe asignar al creador como Owner y auditar en el tenant."""
    owner = User.objects.create_user(
        email="owner@example.com",
        full_name="Owner One",
        password="NexoFlow#Secure2026!",
    )
    client = _auth_client_for(owner)

    res = client.post(
        reverse("organization-list-create"),
        {"name": "Acme Corp", "slug": "acme-corp"},
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    org_id = res.json()["organization"]["id"]
    assert res.json()["membership"]["role"] == OrganizationRole.OWNER

    audit_res = client.get(reverse("organization-audit-logs", kwargs={"org_id": org_id}))
    assert audit_res.status_code == status.HTTP_200_OK
    actions = [item["action"] for item in audit_res.json()["results"]]
    assert "org.created" in actions


@pytest.mark.django_db
def test_rbac_six_roles_and_last_owner_protection():
    """Verifica permisos de los 6 roles RBAC y protección del último Owner."""
    owner = User.objects.create_user(
        email="rbac_owner@example.com",
        full_name="Owner",
        password="NexoFlow#Secure2026!",
    )
    admin = User.objects.create_user(
        email="rbac_admin@example.com",
        full_name="Admin",
        password="NexoFlow#Secure2026!",
    )
    viewer = User.objects.create_user(
        email="rbac_viewer@example.com",
        full_name="Viewer",
        password="NexoFlow#Secure2026!",
    )
    platform_admin = User.objects.create_user(
        email="platform@example.com",
        full_name="Platform Admin",
        password="NexoFlow#Secure2026!",
        is_platform_admin=True,
    )

    org = Organization.objects.create(name="RBAC Org", slug="rbac-org")
    owner_m = Membership.objects.create(organization=org, user=owner, role=OrganizationRole.OWNER)
    Membership.objects.create(organization=org, user=admin, role=OrganizationRole.ADMIN)
    viewer_m = Membership.objects.create(
        organization=org, user=viewer, role=OrganizationRole.VIEWER
    )

    owner_client = _auth_client_for(owner)
    admin_client = _auth_client_for(admin)
    viewer_client = _auth_client_for(viewer)
    platform_client = _auth_client_for(platform_admin)

    # Viewer puede leer org, pero NO actualizarla ni ver auditoría ni gestionar miembros
    assert (
        viewer_client.get(reverse("organization-detail", kwargs={"org_id": org.id})).status_code
        == status.HTTP_200_OK
    )
    assert (
        viewer_client.patch(
            reverse("organization-detail", kwargs={"org_id": org.id}),
            {"name": "Hack"},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        viewer_client.get(reverse("organization-audit-logs", kwargs={"org_id": org.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Admin puede actualizar org y cambiar rol a developer, pero NO asignar/modificar Owner
    assert (
        admin_client.patch(
            reverse("organization-detail", kwargs={"org_id": org.id}),
            {"name": "RBAC Org Updated"},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    assert (
        admin_client.patch(
            reverse(
                "organization-member-detail",
                kwargs={"org_id": org.id, "member_id": viewer_m.id},
            ),
            {"role": OrganizationRole.DEVELOPER},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    assert (
        admin_client.patch(
            reverse(
                "organization-member-detail",
                kwargs={"org_id": org.id, "member_id": viewer_m.id},
            ),
            {"role": OrganizationRole.OWNER},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # El último Owner no puede ser degradado ni eliminado
    assert (
        owner_client.patch(
            reverse(
                "organization-member-detail",
                kwargs={"org_id": org.id, "member_id": owner_m.id},
            ),
            {"role": OrganizationRole.ADMIN},
            format="json",
        ).status_code
        == status.HTTP_400_BAD_REQUEST
    )
    assert (
        owner_client.delete(
            reverse(
                "organization-member-detail",
                kwargs={"org_id": org.id, "member_id": owner_m.id},
            )
        ).status_code
        == status.HTTP_400_BAD_REQUEST
    )

    # Platform Admin tiene visibilidad transversal de auditoría y gestión
    assert (
        platform_client.get(
            reverse("organization-audit-logs", kwargs={"org_id": org.id})
        ).status_code
        == status.HTTP_200_OK
    )


@pytest.mark.django_db
def test_cross_tenant_isolation_blocks_idor():
    """Un usuario de Organización A jamás debe acceder ni modificar recursos de Organización B."""
    user_a = User.objects.create_user(
        email="user_a@example.com",
        full_name="User A",
        password="NexoFlow#Secure2026!",
    )
    user_b = User.objects.create_user(
        email="user_b@example.com",
        full_name="User B",
        password="NexoFlow#Secure2026!",
    )
    org_a = Organization.objects.create(name="Org A", slug="org-a")
    org_b = Organization.objects.create(name="Org B", slug="org-b")
    Membership.objects.create(organization=org_a, user=user_a, role=OrganizationRole.OWNER)
    member_b = Membership.objects.create(
        organization=org_b, user=user_b, role=OrganizationRole.OWNER
    )

    client_a = _auth_client_for(user_a)

    # Listado solo muestra Org A
    list_res = client_a.get(reverse("organization-list-create"))
    assert list_res.status_code == status.HTTP_200_OK
    ids = [o["id"] for o in list_res.json()["organizations"]]
    assert str(org_a.id) in ids
    assert str(org_b.id) not in ids

    # Acceso horizontal a Org B bloqueado con 403
    assert (
        client_a.get(reverse("organization-detail", kwargs={"org_id": org_b.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client_a.get(reverse("organization-members", kwargs={"org_id": org_b.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client_a.get(reverse("organization-audit-logs", kwargs={"org_id": org_b.id})).status_code
        == status.HTTP_403_FORBIDDEN
    )
    assert (
        client_a.patch(
            reverse(
                "organization-member-detail",
                kwargs={"org_id": org_b.id, "member_id": member_b.id},
            ),
            {"role": OrganizationRole.VIEWER},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )
