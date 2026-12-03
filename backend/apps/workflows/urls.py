"""Rutas del módulo de workflows por organización."""

from django.urls import path

from apps.execution.views import ExecuteWorkflowView
from apps.workflows.views import (
    OrganizationScheduleListView,
    WorkflowDetailView,
    WorkflowListCreateView,
    WorkflowNodeTypeListView,
    WorkflowScheduleDetailView,
    WorkflowScheduleListCreateView,
    WorkflowShadowConfigView,
    WorkflowShadowPromoteView,
    WorkflowShadowReportView,
    WorkflowTestCaseDetailView,
    WorkflowTestCaseListCreateView,
    WorkflowTestRunExecuteView,
    WorkflowTestRunListView,
    WorkflowValidateView,
    WorkflowVersionListCreateView,
)

urlpatterns = [
    path("node-types/", WorkflowNodeTypeListView.as_view(), name="workflow-node-types"),
    path("schedules/", OrganizationScheduleListView.as_view(), name="organization-schedules"),
    path("", WorkflowListCreateView.as_view(), name="workflow-list-create"),
    path("<uuid:workflow_id>/", WorkflowDetailView.as_view(), name="workflow-detail"),
    path("<uuid:workflow_id>/execute/", ExecuteWorkflowView.as_view(), name="workflow-execute"),
    path(
        "<uuid:workflow_id>/shadow/",
        WorkflowShadowConfigView.as_view(),
        name="workflow-shadow-config",
    ),
    path(
        "<uuid:workflow_id>/shadow-report/",
        WorkflowShadowReportView.as_view(),
        name="workflow-shadow-report",
    ),
    path(
        "<uuid:workflow_id>/shadow/promote/",
        WorkflowShadowPromoteView.as_view(),
        name="workflow-shadow-promote",
    ),
    path(
        "<uuid:workflow_id>/schedules/",
        WorkflowScheduleListCreateView.as_view(),
        name="workflow-schedules",
    ),
    path(
        "<uuid:workflow_id>/schedules/<uuid:schedule_id>/",
        WorkflowScheduleDetailView.as_view(),
        name="workflow-schedule-detail",
    ),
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
    path(
        "<uuid:workflow_id>/tests/",
        WorkflowTestCaseListCreateView.as_view(),
        name="workflow-tests",
    ),
    path(
        "<uuid:workflow_id>/tests/<uuid:test_case_id>/",
        WorkflowTestCaseDetailView.as_view(),
        name="workflow-test-detail",
    ),
    path(
        "<uuid:workflow_id>/tests/run/",
        WorkflowTestRunExecuteView.as_view(),
        name="workflow-tests-run",
    ),
    path(
        "<uuid:workflow_id>/tests/runs/",
        WorkflowTestRunListView.as_view(),
        name="workflow-tests-runs",
    ),
]
