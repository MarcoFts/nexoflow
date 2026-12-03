"""Vistas API para gestión de conectores, webhooks HMAC e ingesta pública."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.integrations.models import Integration, WebhookDeliveryLog, WebhookEndpoint
from apps.integrations.serializers import (
    IntegrationCreateSerializer,
    IntegrationSerializer,
    IntegrationUpdateSerializer,
    WebhookDeliveryLogSerializer,
    WebhookEndpointCreateSerializer,
    WebhookEndpointSerializer,
)
from apps.integrations.services import (
    create_integration,
    create_webhook_endpoint,
    delete_integration,
    delete_webhook_endpoint,
    ingest_inbound_webhook,
    rotate_integration_secrets,
    rotate_webhook_endpoint_secret,
    test_integration,
    update_integration,
)
from apps.organizations.permissions import HasOrganizationPermission
from apps.workflows.models import Workflow


def _get_org_integration(request: Request, integration_id) -> Integration:
    """Obtiene una integración perteneciente a la organización validada."""
    integration = (
        Integration.objects.for_organization(request.organization.id)
        .filter(id=integration_id)
        .first()
    )
    if integration is None:
        raise NotFound("Integración no encontrada en esta organización.")
    return integration


def _get_org_webhook_endpoint(request: Request, endpoint_id) -> WebhookEndpoint:
    """Obtiene un endpoint webhook perteneciente a la organización validada."""
    endpoint = (
        WebhookEndpoint.objects.select_related("workflow")
        .for_organization(request.organization.id)
        .filter(id=endpoint_id)
        .first()
    )
    if endpoint is None:
        raise NotFound("Endpoint webhook no encontrado en esta organización.")
    return endpoint


class IntegrationListCreateView(APIView):
    """Lista y crea integraciones de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige integrations:read para lectura e integrations:manage para escritura."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "integrations:read"
        return "integrations:manage"

    @extend_schema(summary="Listar integraciones", tags=["Integrations"])
    def get(self, request: Request, org_id) -> Response:
        """Lista conectores configurados en la organización dentro de contexto RLS."""
        with tenant_transaction(request.organization.id):
            qs = Integration.objects.for_organization(request.organization.id).order_by(
                "-updated_at"
            )
            integ_type = request.query_params.get("integration_type")
            if integ_type:
                qs = qs.filter(integration_type=integ_type)
            data = IntegrationSerializer(list(qs), many=True).data
        return Response({"integrations": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=IntegrationCreateSerializer,
        summary="Crear integración",
        tags=["Integrations"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un nuevo conector cifrando sus secretos con AES-256-GCM."""
        serializer = IntegrationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        integration = create_integration(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            integration_type=serializer.validated_data["integration_type"],
            description=serializer.validated_data.get("description", ""),
            config_json=serializer.validated_data.get("config_json") or {},
            secrets_map=serializer.validated_data.get("secrets") or {},
        )
        return Response(
            {"integration": IntegrationSerializer(integration).data},
            status=status.HTTP_201_CREATED,
        )


class IntegrationDetailView(APIView):
    """Consulta, actualiza o elimina una integración específica."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige integrations:read en GET e integrations:manage en PATCH/DELETE."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "integrations:read"
        return "integrations:manage"

    @extend_schema(summary="Detalle de integración", tags=["Integrations"])
    def get(self, request: Request, org_id, integration_id) -> Response:
        """Retorna el detalle de una integración sin exponer secretos."""
        with tenant_transaction(request.organization.id):
            integration = _get_org_integration(request, integration_id)
            data = IntegrationSerializer(integration).data
        return Response({"integration": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=IntegrationUpdateSerializer,
        summary="Actualizar integración",
        tags=["Integrations"],
    )
    def patch(self, request: Request, org_id, integration_id) -> Response:
        """Actualiza metadatos, configuración o secretos cifrados del conector."""
        integration = _get_org_integration(request, integration_id)
        serializer = IntegrationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_integration(
            organization=request.organization,
            integration=integration,
            actor=request.user,
            name=serializer.validated_data.get("name"),
            status_value=serializer.validated_data.get("status"),
            description=serializer.validated_data.get("description"),
            config_json=serializer.validated_data.get("config_json"),
            secrets_map=serializer.validated_data.get("secrets"),
            remove_secret_keys=serializer.validated_data.get("remove_secret_keys"),
        )
        return Response(
            {"integration": IntegrationSerializer(updated).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Eliminar integración", tags=["Integrations"])
    def delete(self, request: Request, org_id, integration_id) -> Response:
        """Elimina una integración de la organización."""
        integration = _get_org_integration(request, integration_id)
        delete_integration(
            organization=request.organization,
            integration=integration,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class IntegrationTestView(APIView):
    """Prueba conectividad y protección SSRF de un conector."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Probar integración", tags=["Integrations"])
    def post(self, request: Request, org_id, integration_id) -> Response:
        """Ejecuta una prueba controlada sobre el conector."""
        integration = _get_org_integration(request, integration_id)
        result = test_integration(
            organization=request.organization,
            integration=integration,
            actor=request.user,
        )
        integration.refresh_from_db()
        return Response(
            {
                "result": result,
                "integration": IntegrationSerializer(integration).data,
            },
            status=status.HTTP_200_OK,
        )


class IntegrationRotateSecretsView(APIView):
    """Rota los secretos cifrados hacia la clave activa del keyring."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Rotar claves de cifrado", tags=["Integrations"])
    def post(self, request: Request, org_id, integration_id) -> Response:
        """Recifra secretos existentes con la versión de clave activa."""
        integration = _get_org_integration(request, integration_id)
        rotated = rotate_integration_secrets(
            organization=request.organization,
            integration=integration,
            actor=request.user,
        )
        return Response(
            {"integration": IntegrationSerializer(rotated).data},
            status=status.HTTP_200_OK,
        )


class WebhookEndpointListCreateView(APIView):
    """Lista y crea endpoints webhook entrantes firmados con HMAC-SHA256."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige integrations:read para listar e integrations:manage para crear."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "integrations:read"
        return "integrations:manage"

    @extend_schema(summary="Listar webhooks entrantes", tags=["Integrations"])
    def get(self, request: Request, org_id) -> Response:
        """Lista los endpoints webhook entrantes de la organización."""
        with tenant_transaction(request.organization.id):
            qs = (
                WebhookEndpoint.objects.select_related("workflow")
                .for_organization(request.organization.id)
                .order_by("-created_at")
            )
            data = WebhookEndpointSerializer(list(qs), many=True).data
        return Response({"webhook_endpoints": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=WebhookEndpointCreateSerializer,
        summary="Crear webhook entrante",
        tags=["Integrations"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un endpoint webhook y devuelve su secreto HMAC por única vez."""
        serializer = WebhookEndpointCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workflow = (
            Workflow.objects.for_organization(request.organization.id)
            .filter(id=serializer.validated_data["workflow_id"])
            .first()
        )
        if workflow is None:
            raise NotFound("Workflow no encontrado en esta organización.")

        endpoint, plain_secret = create_webhook_endpoint(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            workflow=workflow,
            replay_window_seconds=serializer.validated_data["replay_window_seconds"],
        )
        return Response(
            {
                "webhook_endpoint": WebhookEndpointSerializer(endpoint).data,
                "signing_secret": plain_secret,
            },
            status=status.HTTP_201_CREATED,
        )


class WebhookEndpointDeleteView(APIView):
    """Elimina un endpoint webhook entrante."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Eliminar webhook entrante", tags=["Integrations"])
    def delete(self, request: Request, org_id, endpoint_id) -> Response:
        """Elimina el endpoint webhook indicado."""
        endpoint = _get_org_webhook_endpoint(request, endpoint_id)
        delete_webhook_endpoint(
            organization=request.organization,
            endpoint=endpoint,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class WebhookEndpointRotateSecretView(APIView):
    """Rota el secreto HMAC-SHA256 de un endpoint webhook entrante."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Rotar secreto HMAC", tags=["Integrations"])
    def post(self, request: Request, org_id, endpoint_id) -> Response:
        """Genera un nuevo secreto HMAC y lo devuelve una única vez."""
        endpoint = _get_org_webhook_endpoint(request, endpoint_id)
        updated, plain_secret = rotate_webhook_endpoint_secret(
            organization=request.organization,
            endpoint=endpoint,
            actor=request.user,
        )
        return Response(
            {
                "webhook_endpoint": WebhookEndpointSerializer(updated).data,
                "signing_secret": plain_secret,
            },
            status=status.HTTP_200_OK,
        )


class WebhookDeliveryListView(APIView):
    """Lista la bitácora reciente de entregas webhook entrantes y salientes."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:read"

    @extend_schema(summary="Listar entregas de webhooks", tags=["Integrations"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna las últimas 50 entregas registradas en la organización."""
        with tenant_transaction(request.organization.id):
            qs = WebhookDeliveryLog.objects.for_organization(request.organization.id).order_by(
                "-created_at"
            )[:50]
            data = WebhookDeliveryLogSerializer(list(qs), many=True).data
        return Response({"deliveries": data}, status=status.HTTP_200_OK)


class WebhookIngestPublicView(APIView):
    """Endpoint público firmado con HMAC-SHA256 para recibir eventos externos."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook_ingest"

    @extend_schema(summary="Ingestar webhook entrante HMAC", tags=["Webhooks"])
    def post(self, request: Request, org_id, public_token: str) -> Response:
        """Valida firma HMAC + anti-replay y encola ejecución idempotente."""
        result = ingest_inbound_webhook(
            org_id=org_id,
            public_token=public_token,
            raw_body=request.body,
            headers=request.headers,
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)
