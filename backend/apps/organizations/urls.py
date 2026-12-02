"""Rutas del módulo de organizaciones, membresías y auditoría por tenant."""

from django.urls import path

from apps.organizations.views import (
    OrganizationAuditLogListView,
    OrganizationDetailView,
    OrganizationListCreateView,
    OrganizationMemberDetailView,
    OrganizationMemberListCreateView,
)

urlpatterns = [
    path("", OrganizationListCreateView.as_view(), name="organization-list-create"),
    path("<uuid:org_id>/", OrganizationDetailView.as_view(), name="organization-detail"),
    path(
        "<uuid:org_id>/members/",
        OrganizationMemberListCreateView.as_view(),
        name="organization-members",
    ),
    path(
        "<uuid:org_id>/members/<uuid:member_id>/",
        OrganizationMemberDetailView.as_view(),
        name="organization-member-detail",
    ),
    path(
        "<uuid:org_id>/audit-logs/",
        OrganizationAuditLogListView.as_view(),
        name="organization-audit-logs",
    ),
]
