"""Vistas API para proveedores IA, prompts versionados, consumo y playground."""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.tenancy import tenant_transaction
from apps.intelligence.copilot import (
    diagnose_execution_failure,
    generate_workflow_from_prompt,
)
from apps.intelligence.guardrails import AIQuotaExceededError, PromptInjectionError
from apps.intelligence.models import AIProviderConfig, AIRoutingPolicy, PromptTemplate
from apps.intelligence.serializers import (
    AIPlaygroundSerializer,
    AIProviderConfigSerializer,
    AIProviderCreateSerializer,
    AIRoutingPolicyCreateSerializer,
    AIRoutingPolicySerializer,
    AIUsageLogSerializer,
    CopilotDiagnoseSerializer,
    CopilotGenerateWorkflowSerializer,
    PromptTemplateCreateSerializer,
    PromptTemplateSerializer,
)
from apps.intelligence.services import (
    create_prompt_template,
    create_provider_config,
    create_routing_policy,
    delete_provider_config,
    delete_routing_policy,
    get_ai_usage_summary,
    run_ai_task,
)
from apps.organizations.permissions import HasOrganizationPermission


class AIProviderListCreateView(APIView):
    """Lista y registra proveedores agnósticos de IA por organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige workflows:read en lectura e integrations:manage en creación."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "workflows:read"
        return "integrations:manage"

    @extend_schema(summary="Listar proveedores IA", tags=["Intelligence"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna los proveedores configurados sin exponer API keys."""
        with tenant_transaction(request.organization.id):
            qs = AIProviderConfig.objects.for_organization(request.organization.id).order_by(
                "-is_default", "-updated_at"
            )
            data = AIProviderConfigSerializer(list(qs), many=True).data
        return Response({"providers": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=AIProviderCreateSerializer,
        summary="Crear proveedor IA",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea un proveedor IA cifrando la API key con AES-256-GCM."""
        serializer = AIProviderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider = create_provider_config(
            organization=request.organization,
            actor=request.user,
            name=serializer.validated_data["name"],
            provider_type=serializer.validated_data["provider_type"],
            model_name=serializer.validated_data["model_name"],
            endpoint_url=serializer.validated_data.get("endpoint_url", ""),
            api_key=serializer.validated_data.get("api_key", ""),
            is_default=serializer.validated_data["is_default"],
            pii_protection_mode=serializer.validated_data["pii_protection_mode"],
            monthly_token_budget=serializer.validated_data["monthly_token_budget"],
            monthly_cost_limit_usd=serializer.validated_data["monthly_cost_limit_usd"],
        )
        return Response(
            {"provider": AIProviderConfigSerializer(provider).data},
            status=status.HTTP_201_CREATED,
        )


class AIProviderDeleteView(APIView):
    """Elimina un proveedor IA de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Eliminar proveedor IA", tags=["Intelligence"])
    def delete(self, request: Request, org_id, provider_id) -> Response:
        """Elimina el proveedor indicado dentro de la organización."""
        provider = (
            AIProviderConfig.objects.for_organization(request.organization.id)
            .filter(id=provider_id)
            .first()
        )
        if provider is None:
            raise NotFound("Proveedor IA no encontrado en esta organización.")
        delete_provider_config(
            organization=request.organization,
            provider=provider,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PromptTemplateListCreateView(APIView):
    """Lista y crea versiones inmutables de prompts por organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige workflows:read en lectura y workflows:write en creación."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "workflows:read"
        return "workflows:write"

    @extend_schema(summary="Listar prompts versionados", tags=["Intelligence"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna las versiones de prompts de la organización."""
        with tenant_transaction(request.organization.id):
            qs = PromptTemplate.objects.for_organization(request.organization.id).order_by(
                "key", "-version"
            )
            data = PromptTemplateSerializer(list(qs), many=True).data
        return Response({"prompts": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=PromptTemplateCreateSerializer,
        summary="Crear versión de prompt",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Registra una nueva versión autoincremental de un prompt."""
        serializer = PromptTemplateCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        template = create_prompt_template(
            organization=request.organization,
            actor=request.user,
            key=serializer.validated_data["key"],
            name=serializer.validated_data["name"],
            task_type=serializer.validated_data["task_type"],
            system_prompt=serializer.validated_data["system_prompt"],
            user_prompt_template=serializer.validated_data["user_prompt_template"],
            output_schema_name=serializer.validated_data["output_schema_name"],
        )
        return Response(
            {"prompt": PromptTemplateSerializer(template).data},
            status=status.HTTP_201_CREATED,
        )


class AIUsageSummaryView(APIView):
    """Consulta el consumo de tokens, costos USD e inyecciones bloqueadas."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(summary="Resumen de consumo y costos IA", tags=["Intelligence"])
    def get(self, request: Request, org_id) -> Response:
        """Retorna agregados de los últimos 30 días y bitácora reciente."""
        report = get_ai_usage_summary(request.organization.id)
        return Response(
            {
                "summary": report["summary"],
                "recent_logs": AIUsageLogSerializer(report["recent_logs"], many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class AIPlaygroundView(APIView):
    """Ejecuta una prueba estructurada con guardrails y validación Pydantic."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:execute"

    @extend_schema(
        request=AIPlaygroundSerializer,
        summary="Ejecutar tarea IA en Playground",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Ejecuta inferencia agnóstica con protección contra prompt injection y cuotas."""
        serializer = AIPlaygroundSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider_id = serializer.validated_data.get("provider_id")
        try:
            result = run_ai_task(
                organization=request.organization,
                actor=request.user,
                task_type=serializer.validated_data["task_type"],
                text=serializer.validated_data["text"],
                prompt_template_key=serializer.validated_data["prompt_template_key"],
                output_schema_name=serializer.validated_data["output_schema_name"],
                variables=serializer.validated_data.get("variables") or {},
                provider_id=str(provider_id) if provider_id else None,
                pii_protection_mode=serializer.validated_data.get("pii_protection_mode"),
                use_cache=serializer.validated_data.get("use_cache"),
            )
        except PromptInjectionError as exc:
            return Response(
                {"detail": str(exc), "code": "prompt_injection_blocked"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AIQuotaExceededError as exc:
            return Response(
                {"detail": str(exc), "code": "ai_quota_exceeded"},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        return Response(result, status=status.HTTP_200_OK)


class AIRoutingPolicyListCreateView(APIView):
    """Lista y crea políticas de enrutamiento Multi-LLM, Fallback y PII Vault."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    @property
    def required_permission(self) -> str:
        """Exige workflows:read en lectura e integrations:manage en creación."""
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "workflows:read"
        return "integrations:manage"

    @extend_schema(summary="Listar políticas de enrutamiento IA", tags=["Intelligence"])
    def get(self, request: Request, org_id) -> Response:
        """Lista las políticas de enrutamiento de la organización."""
        with tenant_transaction(request.organization.id):
            qs = (
                AIRoutingPolicy.objects.for_organization(request.organization.id)
                .select_related("primary_provider")
                .order_by("-is_default", "-updated_at")
            )
            data = AIRoutingPolicySerializer(list(qs), many=True).data
        return Response({"routing_policies": data}, status=status.HTTP_200_OK)

    @extend_schema(
        request=AIRoutingPolicyCreateSerializer,
        summary="Crear política de enrutamiento IA",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Crea una nueva política con proveedor primario, fallbacks y PII Vault."""
        serializer = AIRoutingPolicyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = create_routing_policy(
            organization=request.organization,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            {"routing_policy": AIRoutingPolicySerializer(policy).data},
            status=status.HTTP_201_CREATED,
        )


class AIRoutingPolicyDeleteView(APIView):
    """Elimina una política de enrutamiento IA de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "integrations:manage"

    @extend_schema(summary="Eliminar política de enrutamiento IA", tags=["Intelligence"])
    def delete(self, request: Request, org_id, policy_id) -> Response:
        """Elimina la política indicada dentro de la organización."""
        policy = (
            AIRoutingPolicy.objects.for_organization(request.organization.id)
            .filter(id=policy_id)
            .first()
        )
        if policy is None:
            raise NotFound("Política de enrutamiento no encontrada en esta organización.")
        delete_routing_policy(
            organization=request.organization,
            policy=policy,
            actor=request.user,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AICopilotGenerateWorkflowView(APIView):
    """Genera un borrador DAG validado y tests sandbox desde lenguaje natural."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:write"

    @extend_schema(
        request=CopilotGenerateWorkflowSerializer,
        summary="Generar flujo DAG con AI Flow Copilot",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Transforma un prompt en un grafo DAG válido de NexoFlow."""
        serializer = CopilotGenerateWorkflowSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider_id = serializer.validated_data.get("provider_id")
        try:
            result = generate_workflow_from_prompt(
                organization=request.organization,
                actor=request.user,
                prompt=serializer.validated_data["prompt"],
                provider_id=str(provider_id) if provider_id else None,
                pii_protection_mode=serializer.validated_data.get("pii_protection_mode"),
            )
        except PromptInjectionError as exc:
            return Response(
                {"detail": str(exc), "code": "prompt_injection_blocked"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except AIQuotaExceededError as exc:
            return Response(
                {"detail": str(exc), "code": "ai_quota_exceeded"},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        return Response(result, status=status.HTTP_200_OK)


class AICopilotDiagnoseView(APIView):
    """Diagnostica fallos de ejecución o DLQ protegiendo PII con PII Vault."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "workflows:read"

    @extend_schema(
        request=CopilotDiagnoseSerializer,
        summary="Diagnosticar ejecución o DLQ con AI Debugger",
        tags=["Intelligence"],
    )
    def post(self, request: Request, org_id) -> Response:
        """Analiza causa raíz y sugiere override JSON para Time-Travel Replay."""
        serializer = CopilotDiagnoseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exec_id = serializer.validated_data.get("execution_id")
        dlq_id = serializer.validated_data.get("dlq_event_id")
        provider_id = serializer.validated_data.get("provider_id")
        try:
            result = diagnose_execution_failure(
                organization=request.organization,
                actor=request.user,
                execution_id=str(exec_id) if exec_id else None,
                dlq_event_id=str(dlq_id) if dlq_id else None,
                provider_id=str(provider_id) if provider_id else None,
                pii_protection_mode=serializer.validated_data.get("pii_protection_mode"),
            )
        except AIQuotaExceededError as exc:
            return Response(
                {"detail": str(exc), "code": "ai_quota_exceeded"},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        return Response(result, status=status.HTTP_200_OK)
