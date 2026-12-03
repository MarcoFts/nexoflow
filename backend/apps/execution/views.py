"""Vistas API para disparar, supervisar, cancelar y reintentar ejecuciones."""

import contextlib
import json
import time

from django.db import close_old_connections
from django.http import StreamingHttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.execution.events import (
    TERMINAL_STATUSES,
    execution_channel_name,
    format_sse_event,
    get_execution_redis_client,
)
from apps.execution.models import DeadLetterEvent, WorkflowExecution
from apps.execution.serializers import (
    DeadLetterBulkReplaySerializer,
    DeadLetterEventSerializer,
    ExecuteWorkflowSerializer,
    ReplayFromNodeSerializer,
    WorkflowExecutionDetailSerializer,
    WorkflowExecutionSerializer,
)
from apps.execution.services import (
    bulk_replay_dead_letter_events,
    cancel_workflow_execution,
    discard_dead_letter_event,
    replay_dead_letter_event,
    replay_execution_from_node,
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


class EventStreamRenderer(BaseRenderer):
    """Renderizador DRF para respuestas Server-Sent Events (text/event-stream)."""

    media_type = "text/event-stream"
    format = "sse"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        """Retorna el flujo SSE sin re-serialización adicional."""
        return data


class ExecutionStreamView(APIView):
    """Stream SSE en tiempo real para observar nodos de una ejecución."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"
    renderer_classes = [EventStreamRenderer, JSONRenderer]

    @extend_schema(summary="Stream SSE de ejecución en vivo", tags=["Executions"])
    def get(self, request: Request, org_id, execution_id) -> StreamingHttpResponse:
        """Emite snapshot inicial y eventos en vivo vía Redis Pub/Sub."""
        with tenant_transaction(request.organization.id):
            execution = _get_org_execution(request, execution_id)
            initial_data = WorkflowExecutionDetailSerializer(execution).data
            initial_status = execution.status

        org_id_str = str(request.organization.id)
        exec_id_str = str(execution_id)
        close_old_connections()

        def event_generator():
            yield format_sse_event("snapshot", initial_data)
            if initial_status in TERMINAL_STATUSES:
                yield format_sse_event("execution.finished", {"status": str(initial_status)})
                return

            client = None
            pubsub = None
            channel = execution_channel_name(org_id_str, exec_id_str)
            try:
                client = get_execution_redis_client()
                pubsub = client.pubsub(ignore_subscribe_messages=True)
                pubsub.subscribe(channel)
                deadline = time.monotonic() + 120.0
                last_heartbeat = time.monotonic()

                while time.monotonic() < deadline:
                    msg = pubsub.get_message(timeout=1.0)
                    if msg and msg.get("type") == "message":
                        raw = msg.get("data")
                        try:
                            parsed = json.loads(raw)
                            ev_name = str(parsed.get("event", "message"))
                            ev_data = parsed.get("data", {})
                        except (TypeError, ValueError):
                            continue
                        yield format_sse_event(ev_name, ev_data)
                        if ev_name == "execution.finished":
                            return
                    elif time.monotonic() - last_heartbeat >= 15.0:
                        yield ": heartbeat\n\n"
                        last_heartbeat = time.monotonic()
            except Exception:  # noqa: BLE001, S110
                return
            finally:
                if pubsub is not None:
                    with contextlib.suppress(Exception):
                        pubsub.close()
                if client is not None:
                    with contextlib.suppress(Exception):
                        client.close()

        response = StreamingHttpResponse(event_generator(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class ExecutionReplayFromNodeView(APIView):
    """Time-Travel Replay: reanuda desde un nodo preservando ancestros completados."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(
        request=ReplayFromNodeSerializer,
        summary="Replay desde nodo específico",
        tags=["Executions"],
    )
    def post(self, request: Request, org_id, execution_id, node_id: str) -> Response:
        """Crea una nueva ejecución Replay a partir del nodo indicado."""
        execution = _get_org_execution(request, execution_id)
        serializer = ReplayFromNodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        replay_exec = replay_execution_from_node(
            organization=request.organization,
            execution=execution,
            node_id=node_id,
            actor=request.user,
            override_context=serializer.validated_data.get("override_context") or None,
        )
        replay_exec.refresh_from_db()
        return Response(
            {"execution": WorkflowExecutionDetailSerializer(replay_exec).data},
            status=status.HTTP_201_CREATED,
        )


def _get_org_dlq_event(request: Request, event_id) -> DeadLetterEvent:
    """Obtiene un evento DLQ perteneciente a la organización validada."""
    event = (
        DeadLetterEvent.objects.for_organization(request.organization.id)
        .select_related("workflow", "resolved_by")
        .filter(id=event_id)
        .first()
    )
    if event is None:
        raise NotFound("Evento DLQ no encontrado en esta organización.")
    return event


class DeadLetterListView(APIView):
    """Lista los eventos capturados en la Dead-Letter Queue de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar Dead-Letter Queue", tags=["Executions"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna eventos DLQ recientes con filtro opcional por estado."""
        with tenant_transaction(request.organization.id):
            qs = (
                DeadLetterEvent.objects.for_organization(request.organization.id)
                .select_related("workflow", "resolved_by")
                .order_by("-created_at")
            )
            status_filter = request.query_params.get("status")
            if status_filter:
                qs = qs.filter(status=status_filter)
            data = DeadLetterEventSerializer(list(qs[:50]), many=True).data
        return Response({"events": data}, status=status.HTTP_200_OK)


class DeadLetterReplayView(APIView):
    """Re-inyecta un evento DLQ pendiente como nueva ejecución."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(summary="Re-inyectar evento DLQ", tags=["Executions"])
    def post(self, request: Request, org_id, event_id) -> Response:
        """Re-encola el payload del evento DLQ en Celery."""
        event = _get_org_dlq_event(request, event_id)
        updated_event, new_exec = replay_dead_letter_event(
            organization=request.organization,
            event=event,
            actor=request.user,
        )
        new_exec.refresh_from_db()
        return Response(
            {
                "event": DeadLetterEventSerializer(updated_event).data,
                "execution": WorkflowExecutionDetailSerializer(new_exec).data,
            },
            status=status.HTTP_200_OK,
        )


class DeadLetterBulkReplayView(APIView):
    """Re-inyecta en lote eventos DLQ pendientes."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(
        request=DeadLetterBulkReplaySerializer,
        summary="Re-inyectar eventos DLQ en lote",
        tags=["Executions"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Re-encola múltiples eventos DLQ pendientes de la organización."""
        serializer = DeadLetterBulkReplaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        replayed = bulk_replay_dead_letter_events(
            organization=request.organization,
            event_ids=serializer.validated_data["event_ids"],
            actor=request.user,
        )
        return Response(
            {
                "replayed_count": len(replayed),
                "events": DeadLetterEventSerializer(replayed, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class DeadLetterDiscardView(APIView):
    """Descarta manualmente un evento DLQ pendiente."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(summary="Descartar evento DLQ", tags=["Executions"])
    def post(self, request: Request, org_id, event_id) -> Response:
        """Marca el evento DLQ como descartado."""
        event = _get_org_dlq_event(request, event_id)
        updated = discard_dead_letter_event(
            organization=request.organization,
            event=event,
            actor=request.user,
        )
        return Response(
            {"event": DeadLetterEventSerializer(updated).data}, status=status.HTTP_200_OK
        )
