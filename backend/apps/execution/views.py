"""Vistas API para disparar, supervisar, cancelar y reintentar ejecuciones."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.execution.models import WorkflowExecution
from apps.execution.serializers import (
    ExecuteWorkflowSerializer,
    WorkflowExecutionDetailSerializer,
    WorkflowExecutionSerializer,
)
from apps.execution.services import (
    cancel_workflow_execution,
    retry_workflow_execution,
    start_workflow_execution,
)
from apps.organizations.permissions import HasOrganizationPermission
from apps.workflows.models import Workflow


def _get_org_execution(request: Request, execution_id) -> WorkflowExecution:
    """Obtiene una ejecución perteneciente a la organización validada."""
    execution = (
        WorkflowExecution.objects.for_organization(request.organization.id)
        .select_related("workflow", "workflow_version", "triggered_by")
        .filter(id=execution_id)
        .first()
    )
    if execution is None:
        raise NotFound("Ejecución no encontrada en esta organización.")
    return execution


class ExecuteWorkflowView(APIView):
    """Inicia una ejecución idempotente de un workflow en Celery."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(
        request=ExecuteWorkflowSerializer,
        summary="Ejecutar workflow",
        tags=["Executions"],
    )
    def post(self, request: Request, org_id, workflow_id) -> Response:
        """Encola la ejecución o devuelve la existente si coincide idempotency_key."""
        workflow = (
            Workflow.objects.for_organization(request.organization.id)
            .filter(id=workflow_id)
            .first()
        )
        if workflow is None:
            raise NotFound("Workflow no encontrado en esta organización.")

        serializer = ExecuteWorkflowSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        header_key = request.headers.get("Idempotency-Key", "").strip()
        idem_key = serializer.validated_data.get("idempotency_key") or header_key

        execution, created = start_workflow_execution(
            organization=request.organization,
            workflow=workflow,
            actor=request.user,
            trigger_payload=serializer.validated_data.get("trigger_payload") or {},
            idempotency_key=idem_key or None,
        )
        # Releer estado tras on_commit (en tests eager la tarea ya finalizó)
        execution.refresh_from_db()
        http_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(
            {
                "created": created,
                "execution": WorkflowExecutionDetailSerializer(execution).data,
            },
            status=http_status,
        )


class ExecutionListView(APIView):
    """Lista las ejecuciones de la organización con filtros por estado o workflow."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar ejecuciones", tags=["Executions"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna las ejecuciones más recientes dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            qs = (
                WorkflowExecution.objects.for_organization(request.organization.id)
                .select_related("workflow", "workflow_version", "triggered_by")
                .order_by("-created_at")
            )
            status_filter = request.query_params.get("status")
            if status_filter:
                qs = qs.filter(status=status_filter)
            workflow_filter = request.query_params.get("workflow_id")
            if workflow_filter:
                qs = qs.filter(workflow_id=workflow_filter)
            data = WorkflowExecutionSerializer(list(qs[:50]), many=True).data
        return Response({"executions": data}, status=status.HTTP_200_OK)


class ExecutionDetailView(APIView):
    """Obtiene el detalle y trazabilidad por nodo de una ejecución."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Detalle de ejecución", tags=["Executions"])
    def get(self, request: Request, org_id, execution_id) -> Response:
        """Retorna la ejecución junto con la línea de tiempo de NodeExecution."""
        with tenant_transaction(request.organization.id):
            execution = _get_org_execution(request, execution_id)
            data = WorkflowExecutionDetailSerializer(execution).data
        return Response({"execution": data}, status=status.HTTP_200_OK)


class ExecutionCancelView(APIView):
    """Cancela una ejecución pendiente, en curso o esperando aprobación."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(summary="Cancelar ejecución", tags=["Executions"])
    def post(self, request: Request, org_id, execution_id) -> Response:
        """Transiciona la ejecución a estado cancelled."""
        execution = _get_org_execution(request, execution_id)
        updated = cancel_workflow_execution(
            organization=request.organization,
            execution=execution,
            actor=request.user,
        )
        return Response(
            {"execution": WorkflowExecutionDetailSerializer(updated).data},
            status=status.HTTP_200_OK,
        )


class ExecutionRetryView(APIView):
    """Reintenta una ejecución fallida conservando nodos ya completados."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(summary="Reintentar ejecución fallida", tags=["Executions"])
    def post(self, request: Request, org_id, execution_id) -> Response:
        """Re-encola la ejecución fallida respetando idempotencia por nodo."""
        execution = _get_org_execution(request, execution_id)
        updated = retry_workflow_execution(
            organization=request.organization,
            execution=execution,
            actor=request.user,
        )
        updated.refresh_from_db()
        return Response(
            {"execution": WorkflowExecutionDetailSerializer(updated).data},
            status=status.HTTP_200_OK,
        )
