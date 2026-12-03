"""Pruebas del endpoint de métricas del Dashboard y aislamiento multi-tenant."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.audit.services import record_audit_event
from apps.core.tenancy import tenant_transaction
from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.organizations.rbac import OrganizationRole


def _auth_client_for(user: User) -> APIClient:
    """Autentica un APIClient mediante login real."""
    client = APIClient()
    res = client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "NexoFlow#Secure2026!"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")
    return client


@pytest.mark.django_db
def test_dashboard_summary_returns_real_metrics_and_respects_rbac_and_isolation():
    """Verifica métricas reales, restricción de auditoría para Viewer y aislamiento cross-tenant."""
    owner = User.objects.create_user(
        email="dash_owner@example.com",
        full_name="Dash Owner",
        password="NexoFlow#Secure2026!",
    )
    viewer = User.objects.create_user(
        email="dash_viewer@example.com",
        full_name="Dash Viewer",
        password="NexoFlow#Secure2026!",
    )
    outsider = User.objects.create_user(
        email="dash_outsider@example.com",
        full_name="Dash Outsider",
        password="NexoFlow#Secure2026!",
    )

    org = Organization.objects.create(name="Dash Org", slug="dash-org")
    other_org = Organization.objects.create(name="Other Org", slug="other-org")
    Membership.objects.create(organization=org, user=owner, role=OrganizationRole.OWNER)
    Membership.objects.create(organization=org, user=viewer, role=OrganizationRole.VIEWER)
    Membership.objects.create(organization=other_org, user=outsider, role=OrganizationRole.OWNER)

    with tenant_transaction(org.id):
        record_audit_event("org.created", organization=org, actor=owner, resource_type="org")

    owner_client = _auth_client_for(owner)
    owner_res = owner_client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert owner_res.status_code == status.HTTP_200_OK
    payload = owner_res.json()
    assert payload["metrics"]["active_members"] == 2
    assert payload["metrics"]["audit_events_30d"] == 1
    assert payload["audit_restricted"] is False
    assert len(payload["recent_activity"]) == 1

    # Viewer puede ver métricas pero no la actividad reciente de auditoría
    viewer_client = _auth_client_for(viewer)
    viewer_res = viewer_client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert viewer_res.status_code == status.HTTP_200_OK
    assert viewer_res.json()["audit_restricted"] is True
    assert viewer_res.json()["recent_activity"] == []

    # Usuario de otra organización es bloqueado con 403
    outsider_client = _auth_client_for(outsider)
    outsider_res = outsider_client.get(reverse("organization-dashboard", kwargs={"org_id": org.id}))
    assert outsider_res.status_code == status.HTTP_403_FORBIDDEN
