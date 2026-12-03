"""Rutas del módulo de workflows por organización."""

from django.urls import path

from apps.execution.views import ExecuteWorkflowView
from apps.workflows.views import (
    WorkflowDetailView,
    WorkflowListCreateView,
    WorkflowNodeTypeListView,
    WorkflowValidateView,
    WorkflowVersionListCreateView,
)

urlpatterns = [
    path("node-types/", WorkflowNodeTypeListView.as_view(), name="workflow-node-types"),
    path("", WorkflowListCreateView.as_view(), name="workflow-list-create"),
    path("<uuid:workflow_id>/", WorkflowDetailView.as_view(), name="workflow-detail"),
    path("<uuid:workflow_id>/execute/", ExecuteWorkflowView.as_view(), name="workflow-execute"),
    path(
        "<uuid:workflow_id>/versions/",
        WorkflowVersionListCreateView.as_view(),
        name="workflow-versions",
    ),
    path(
        "<uuid:workflow_id>/validate/",
        WorkflowValidateView.as_view(),
        name="workflow-validate",
    ),
]
