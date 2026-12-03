"""Vistas API del módulo Data Engine acotadas por organización."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.data_engine.models import DataPipeline, DataPipelineRun
from apps.data_engine.serializers import (
    DataPipelineCreateSerializer,
    DataPipelineRunInputSerializer,
    DataPipelineRunSerializer,
    DataPipelineSerializer,
)
from apps.data_engine.services import (
    create_data_pipeline,
    delete_data_pipeline,
    execute_data_pipeline,
)
from apps.organizations.permissions import HasOrganizationPermission


class DataPipelineListCreateView(APIView):
    """Lista y crea pipelines declarativos de normalización y calidad."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige workflows:read en lectura y workflows:write en creación."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "workflows:read"
        return "workflows:write"

    @extend_schema(summary="Listar pipelines de datos", tags=["Data Engine"])
    def get(self, request: Request, org_id) -> Response:
        """Lista pipelines activos dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            qs = DataPipeline.objects.for_organization(request.organization.id).order_by(
                "-updated_at"
            )
            data = DataPipelineSerializer(list(qs), many=True).data
        return Response({"pipelines": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=DataPipelineCreateSerializer,
        summary="Crear pipeline de datos",
        tags=["Data Engine"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un pipeline validando sus reglas declarativas."""
        serializer = DataPipelineCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pipeline = create_data_pipeline(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            description=serializer.validated_data.get("description", ""),
            rules_json=serializer.validated_data.get("rules_json") or [],
            quality_checks_json=serializer.validated_data.get("quality_checks_json") or [],
        )
        return Response(
            {"pipeline": DataPipelineSerializer(pipeline).data},
            status=status.HTTP_201_CREATED,
        )


class DataPipelineDeleteView(APIView):
    """Elimina un pipeline de datos de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    @extend_schema(summary="Eliminar pipeline de datos", tags=["Data Engine"])
    def delete(self, request: Request, org_id, pipeline_id) -> Response:
        """Elimina el pipeline indicado."""
        pipeline = (
            DataPipeline.objects.for_organization(request.organization.id)
            .filter(id=pipeline_id)
            .first()
        )
        if pipeline is None:
            raise NotFound("Pipeline de datos no encontrado en esta organización.")
        delete_data_pipeline(
            organization=request.organization,
            pipeline=pipeline,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DataPipelineRunView(APIView):
    """Ejecuta un pipeline sobre un lote de registros y evalúa calidad."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(
        request=DataPipelineRunInputSerializer,
        summary="Ejecutar pipeline de datos",
        tags=["Data Engine"],
    )
    def post(self, request: Request, org_id, pipeline_id) -> Response:
        """Normaliza y evalúa calidad sobre los registros enviados."""
        pipeline = (
            DataPipeline.objects.for_organization(request.organization.id)
            .filter(id=pipeline_id, is_active=True)
            .first()
        )
        if pipeline is None:
            raise NotFound("Pipeline de datos no encontrado en esta organización.")

        serializer = DataPipelineRunInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = execute_data_pipeline(
            organization=request.organization,
            pipeline=pipeline,
            actor=request.user,
            records=serializer.validated_data["records"],
        )
        return Response(result, status=status.HTTP_200_OK)


class DataPipelineRunListView(APIView):
    """Lista las ejecuciones recientes de pipelines de datos."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Historial de ejecuciones de datos", tags=["Data Engine"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna las últimas 30 corridas registradas en la organización."""
        with tenant_transaction(request.organization.id):
            qs = (
                DataPipelineRun.objects.select_related("pipeline")
                .for_organization(request.organization.id)
                .order_by("-created_at")[:30]
            )
            data = DataPipelineRunSerializer(list(qs), many=True).data
        return Response({"runs": data}, status=status.HTTP_200_OK)
