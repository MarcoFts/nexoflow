"""Vistas API para aprobaciones Human-in-the-Loop y notificaciones."""

from django.contrib.auth import get_user_model
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.identity.step_up import require_step_up
from apps.notifications.models import ApprovalRequest, Notification
from apps.notifications.serializers import (
    ApprovalDecisionSerializer,
    ApprovalRequestSerializer,
    NotificationSerializer,
    SignedApprovalCreateSerializer,
    SignedApprovalDecisionSerializer,
)
from apps.notifications.services import (
    consume_signed_approval_decision,
    create_signed_approval_token,
    decide_approval_request,
    inspect_signed_approval_token,
    mark_notification_read,
)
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

        if approval.require_step_up:
            require_step_up(request, reason="approval_decision", force=True)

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


class ApprovalSignedLinkCreateView(APIView):
    """Genera un enlace firmado de un solo uso para decidir una aprobación."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "approvals:decide"

    @extend_schema(
        request=SignedApprovalCreateSerializer,
        summary="Generar enlace firmado de aprobación",
        tags=["Approvals"],
    )
    def post(self, request: Request, org_id, approval_id) -> Response:
        """Emite un token opaco de un solo uso y devuelve la ruta de confirmación."""
        approval = (
            ApprovalRequest.objects.for_organization(request.organization.id)
            .filter(id=approval_id)
            .first()
        )
        if approval is None:
            raise NotFound("Solicitud de aprobación no encontrada en esta organización.")

        if approval.require_step_up:
            require_step_up(request, reason="approval_decision", force=True)

        serializer = SignedApprovalCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intended_user_id = serializer.validated_data.get("intended_user_id")
        if intended_user_id:
            user_model = get_user_model()
            intended_user = user_model.objects.filter(id=intended_user_id, is_active=True).first()
            if intended_user is None:
                raise NotFound("Usuario destino no encontrado.")
        else:
            intended_user = request.user

        record, raw_token = create_signed_approval_token(
            organization=request.organization,
            approval=approval,
            intended_user=intended_user,
            actor=request.user,
            ttl_hours=serializer.validated_data["ttl_hours"],
        )
        confirm_path = f"/approvals/confirm?org={request.organization.id}&token={raw_token}"
        return Response(
            {
                "token": raw_token,
                "expires_at": record.expires_at,
                "confirm_path": confirm_path,
            },
            status=status.HTTP_201_CREATED,
        )


class SignedApprovalPublicView(APIView):
    """Inspecciona (GET) y decide (POST) una aprobación mediante enlace firmado HMAC."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(summary="Inspeccionar enlace firmado de aprobación", tags=["Approvals"])
    def get(self, request: Request, org_id) -> Response:
        """Muestra resumen de la solicitud sin consumir el token (anti-scanner)."""
        raw_token = request.query_params.get("token", "").strip()
        if not raw_token:
            raise NotFound("Token requerido.")
        record = inspect_signed_approval_token(organization_id=org_id, raw_token=raw_token)
        return Response(
            {
                "approval": ApprovalRequestSerializer(record.approval).data,
                "intended_user_email": record.intended_user.email,
                "expires_at": record.expires_at,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        request=SignedApprovalDecisionSerializer,
        summary="Decidir aprobación mediante enlace firmado",
        tags=["Approvals"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Consume el token de un solo uso y registra la decisión humana."""
        serializer = SignedApprovalDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = consume_signed_approval_decision(
            organization_id=org_id,
            raw_token=serializer.validated_data["token"],
            decision=serializer.validated_data["decision"],
            comment=serializer.validated_data.get("comment", ""),
        )
        updated.refresh_from_db()
        return Response(
            {"approval": ApprovalRequestSerializer(updated).data},
            status=status.HTTP_200_OK,
        )
