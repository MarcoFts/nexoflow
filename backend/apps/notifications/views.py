"""Vistas API para aprobaciones Human-in-the-Loop y notificaciones."""

from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.notifications.models import ApprovalRequest, Notification
from apps.notifications.serializers import (
    ApprovalDecisionSerializer,
    ApprovalRequestSerializer,
    NotificationSerializer,
)
from apps.notifications.services import decide_approval_request, mark_notification_read
from apps.organizations.permissions import HasOrganizationPermission


class NotificationListView(APIView):
    """Lista las notificaciones recientes de la organización o dirigidas al usuario."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Listar notificaciones", tags=["Notifications"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna las últimas 50 notificaciones dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            qs = (
                Notification.objects.for_organization(request.organization.id)
                .filter(Q(recipient__isnull=True) | Q(recipient=request.user))
                .order_by("-created_at")[:50]
            )
            data = NotificationSerializer(list(qs), many=True).data
        return Response({"notifications": data}, status=status.HTTP_200_OK)


class NotificationReadView(APIView):
    """Marca una notificación como leída."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Marcar notificación como leída", tags=["Notifications"])
    def post(self, request: Request, org_id, notification_id) -> Response:
        """Actualiza el estado de lectura de la notificación."""
        notif = (
            Notification.objects.for_organization(request.organization.id)
            .filter(Q(recipient__isnull=True) | Q(recipient=request.user), id=notification_id)
            .first()
        )
        if notif is None:
            raise NotFound("Notificación no encontrada en esta organización.")
        updated = mark_notification_read(organization=request.organization, notification=notif)
        return Response({"notification": NotificationSerializer(updated).data})


class ApprovalListView(APIView):
    """Lista solicitudes de aprobación humana de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Listar aprobaciones", tags=["Approvals"])
    def get(self, request: Request, org_id) -> Response:
        """Lista aprobaciones con filtro opcional por estado."""
        with tenant_transaction(request.organization.id):
            qs = (
                ApprovalRequest.objects.select_related("execution", "decided_by")
                .for_organization(request.organization.id)
                .order_by("-created_at")
            )
            status_filter = request.query_params.get("status")
            if status_filter:
                qs = qs.filter(status=status_filter)
            data = ApprovalRequestSerializer(list(qs[:50]), many=True).data
        return Response({"approvals": data}, status=status.HTTP_200_OK)


class ApprovalDecideView(APIView):
    """Aprueba o rechaza una solicitud pendiente y reanuda/cancela la ejecución."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "approvals:decide"

    @extend_schema(
        request=ApprovalDecisionSerializer,
        summary="Decidir aprobación humana",
        tags=["Approvals"],
    )
    def post(self, request: Request, org_id, approval_id) -> Response:
        """Registra la decisión humana y reanuda el DAG si fue aprobada."""
        approval = (
            ApprovalRequest.objects.select_related("execution", "node_execution")
            .for_organization(request.organization.id)
            .filter(id=approval_id)
            .first()
        )
        if approval is None:
            raise NotFound("Solicitud de aprobación no encontrada en esta organización.")

        serializer = ApprovalDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated = decide_approval_request(
            organization=request.organization,
            approval=approval,
            actor=request.user,
            membership=request.membership,
            decision=serializer.validated_data["decision"],
            comment=serializer.validated_data.get("comment", ""),
        )
        updated.refresh_from_db()
        updated.execution.refresh_from_db()
        return Response(
            {"approval": ApprovalRequestSerializer(updated).data},
            status=status.HTTP_200_OK,
        )
