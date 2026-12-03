"""Rutas API del módulo Data Engine acotadas por organización."""

from django.urls import path

from apps.data_engine.views import (
    DataPipelineDeleteView,
    DataPipelineListCreateView,
    DataPipelineRunListView,
    DataPipelineRunView,
)

urlpatterns = [
    path("pipelines/", DataPipelineListCreateView.as_view(), name="data-pipeline-list-create"),
    path(
        "pipelines/<uuid:pipeline_id>/",
        DataPipelineDeleteView.as_view(),
        name="data-pipeline-delete",
    ),
    path(
        "pipelines/<uuid:pipeline_id>/run/",
        DataPipelineRunView.as_view(),
        name="data-pipeline-run",
    ),
    path("runs/", DataPipelineRunListView.as_view(), name="data-pipeline-runs"),
]
