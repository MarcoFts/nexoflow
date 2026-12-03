"""Rutas del Execution Center por organización."""

from django.urls import path

from apps.execution.views import (
    DeadLetterBulkReplayView,
    DeadLetterDiscardView,
    DeadLetterListView,
    DeadLetterReplayView,
    ExecutionCancelView,
    ExecutionDetailView,
    ExecutionListView,
    ExecutionReplayFromNodeView,
    ExecutionRetryView,
    ExecutionStreamView,
)

urlpatterns = [
    path("", ExecutionListView.as_view(), name="execution-list"),
    path("dlq/", DeadLetterListView.as_view(), name="execution-dlq-list"),
    path("dlq/bulk-replay/", DeadLetterBulkReplayView.as_view(), name="execution-dlq-bulk-replay"),
    path(
        "dlq/<uuid:event_id>/replay/",
        DeadLetterReplayView.as_view(),
        name="execution-dlq-replay",
    ),
    path(
        "dlq/<uuid:event_id>/discard/",
        DeadLetterDiscardView.as_view(),
        name="execution-dlq-discard",
    ),
    path("<uuid:execution_id>/", ExecutionDetailView.as_view(), name="execution-detail"),
    path("<uuid:execution_id>/stream/", ExecutionStreamView.as_view(), name="execution-stream"),
    path("<uuid:execution_id>/cancel/", ExecutionCancelView.as_view(), name="execution-cancel"),
    path("<uuid:execution_id>/retry/", ExecutionRetryView.as_view(), name="execution-retry"),
    path(
        "<uuid:execution_id>/replay-from/<str:node_id>/",
        ExecutionReplayFromNodeView.as_view(),
        name="execution-replay-from-node",
    ),
]
