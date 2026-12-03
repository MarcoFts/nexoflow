"""Vistas API para workflows, catálogo de nodos, versionado y validación DAG."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.organizations.permissions import HasOrganizationPermission
from apps.workflows.models import Workflow
from apps.workflows.node_schemas import NODE_TYPE_CATALOG
from apps.workflows.serializers import (
    WorkflowCreateSerializer,
    WorkflowSerializer,
    WorkflowUpdateSerializer,
    WorkflowValidateSerializer,
    WorkflowVersionCreateSerializer,
    WorkflowVersionSerializer,
)
from apps.workflows.services import (
    archive_workflow,
    create_workflow,
    create_workflow_version,
    update_workflow,
)
from apps.workflows.validator import validate_workflow_definition


def _get_org_workflow(request: Request, workflow_id) -> Workflow:
    """Obtiene un workflow perteneciente a la organización activa validada."""
    workflow = (
        Workflow.objects.for_organization(request.organization.id).filter(id=workflow_id).first()
    )
    if workflow is None:
        raise NotFound("Workflow no encontrado en esta organización.")
    return workflow


class WorkflowNodeTypeListView(APIView):
    """Retorna el catálogo oficial de los 10 tipos de nodos y sus contratos I/O."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar catálogo de nodos soportados", tags=["Workflows"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna los 10 tipos iniciales de nodos con su esquema por defecto."""
        return Response({"node_types": NODE_TYPE_CATALOG}, status=status.HTTP_200_OK)


class WorkflowListCreateView(APIView):
    """Lista los workflows de la organización o crea uno nuevo con su versión v1."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "POST":
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Listar workflows de la organización", tags=["Workflows"])
    def get(self, request: Request, org_id) -> Response:
        """Lista los workflows filtrados por organización dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            workflows = list(
                Workflow.objects.for_organization(request.organization.id).order_by("-updated_at")
            )
            data = WorkflowSerializer(workflows, many=True).data
        return Response({"workflows": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowCreateSerializer,
        summary="Crear workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un workflow y su versión inicial v1."""
        serializer = WorkflowCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workflow, version = create_workflow(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            slug=serializer.validated_data.get("slug") or None,
            description=serializer.validated_data.get("description", ""),
            definition=serializer.validated_data.get("definition"),
        )
        return Response(
            {
                "workflow": WorkflowSerializer(workflow).data,
                "latest_version": WorkflowVersionSerializer(version).data,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkflowDetailView(APIView):
    """Consulta, actualiza o archiva un workflow específico."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method in {"PATCH", "DELETE"}:
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Detalle de workflow y su última versión", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Retorna el workflow y su versión vigente dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            workflow = _get_org_workflow(request, workflow_id)
            latest_version = workflow.versions.order_by("-version_number").first()
            payload = {
                "workflow": WorkflowSerializer(workflow).data,
                "latest_version": (
                    WorkflowVersionSerializer(latest_version).data if latest_version else None
                ),
            }
        return Response(payload, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowUpdateSerializer,
        summary="Actualizar workflow",
        tags=["Workflows"],
    )
    def patch(self, request: Request, org_id, workflow_id) -> Response:
        """Actualiza nombre, descripción o estado del workflow."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_workflow(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            data=serializer.validated_data,
        )
        return Response({"workflow": WorkflowSerializer(updated).data}, status=status.HTTP_200_OK)

    @extend_schema(summary="Archivar workflow", tags=["Workflows"])
    def delete(self, request: Request, org_id, workflow_id) -> Response:
        """Archiva el workflow conservando su historial inmutable de versiones."""
        workflow = _get_org_workflow(request, workflow_id)
        archive_workflow(organization=request.organization, workflow=workflow, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowVersionListCreateView(APIView):
    """Lista el historial inmutable de versiones o crea una nueva versión."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        if self.request.method == "POST":
            self.required_permission = "workflows:write"
        else:
            self.required_permission = "workflows:read"
        return super().get_permissions()

    @extend_schema(summary="Historial de versiones del workflow", tags=["Workflows"])
    def get(self, request: Request, org_id, workflow_id) -> Response:
        """Retorna todas las versiones inmutables del workflow ordenadas de reciente a antigua."""
        with tenant_transaction(request.organization.id):
            workflow = _get_org_workflow(request, workflow_id)
            versions = list(workflow.versions.select_related("created_by").all())
            data = WorkflowVersionSerializer(versions, many=True).data
        return Response({"versions": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WorkflowVersionCreateSerializer,
        summary="Guardar nueva versión inmutable",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Valida el grafo y persiste una nueva versión inmutable."""
        workflow = _get_org_workflow(request, workflow_id)
        serializer = WorkflowVersionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version, validation = create_workflow_version(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            definition=serializer.validated_data["definition"],
            changelog=serializer.validated_data.get("changelog", ""),
        )
        return Response(
            {
                "version": WorkflowVersionSerializer(version).data,
                "validation": validation,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkflowValidateView(APIView):
    """Valida una definición de grafo DAG antes de guardarla o ejecutarla."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(
        request=WorkflowValidateSerializer,
        summary="Validar grafo de workflow",
        tags=["Workflows"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Ejecuta validación estructural, de contratos y aciclicidad sobre el grafo."""
        _get_org_workflow(request, workflow_id)
        serializer = WorkflowValidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validation = validate_workflow_definition(serializer.validated_data["definition"])
        return Response(validation, status=status.HTTP_200_OK)
