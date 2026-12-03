"""Rutas del Execution Center por organización."""

from django.urls import path

from apps.execution.views import (
    ExecutionCancelView,
    ExecutionDetailView,
    ExecutionListView,
    ExecutionRetryView,
)

urlpatterns = [
    path("", ExecutionListView.as_view(), name="execution-list"),
    path("<uuid:execution_id>/", ExecutionDetailView.as_view(), name="execution-detail"),
    path("<uuid:execution_id>/cancel/", ExecutionCancelView.as_view(), name="execution-cancel"),
    path("<uuid:execution_id>/retry/", ExecutionRetryView.as_view(), name="execution-retry"),
]
