"""Vistas API del Security Hub por organización (Audit Verify, SSO, API Keys, Egress, KMS, SIEM)."""

import hashlib
import secrets

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import SIEMExportConfig
from apps.audit.serializers import SIEMExportConfigSerializer, SIEMExportCreateSerializer
from apps.audit.services import (
    create_siem_config,
    delete_siem_config,
    record_audit_event,
    verify_audit_chain,
)
from apps.core.crypto import get_key_provider
from apps.core.tenancy import tenant_transaction
from apps.identity.models import SSOProviderConfig
from apps.identity.sso import create_sso_provider
from apps.identity.step_up import require_step_up
from apps.integrations.models import OrganizationEgressRule
from apps.integrations.ssrf import validate_domain_pattern
from apps.organizations.kms import (
    crypto_shred_organization,
    get_or_create_active_envelope,
    rotate_org_dek,
)
from apps.organizations.models import OrganizationAPIKey, OrganizationKeyEnvelope
from apps.organizations.permissions import HasOrganizationPermission
from apps.organizations.rbac import ALL_PERMISSIONS


class OrganizationAuditVerifyView(APIView):
    """Verifica la integridad criptográfica de toda la cadena AuditLog de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "audit:read"

    @extend_schema(summary="Verificar integridad de cadena AuditLog", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        report = verify_audit_chain(request.organization.id)
        return Response({"verification": report}, status=status.HTTP_200_OK)


class OrganizationSSOListCreateView(APIView):
    """Lista o crea configuraciones de proveedores SSO OIDC para la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        self.required_permission = "org:update" if self.request.method == "POST" else "org:read"
        return super().get_permissions()

    @extend_schema(summary="Listar proveedores SSO OIDC", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        with tenant_transaction(request.organization.id):
            providers = list(
                SSOProviderConfig.objects.for_organization(request.organization.id).order_by(
                    "-created_at"
                )
            )
        return Response(
            {
                "providers": [
                    {
                        "id": str(p.id),
                        "name": p.name,
                        "issuer_url": p.issuer_url,
                        "client_id": p.client_id,
                        "allowed_domains": p.allowed_domains,
                        "group_role_mapping_json": p.group_role_mapping_json,
                        "default_role": p.default_role,
                        "jit_provisioning": p.jit_provisioning,
                        "enforce_sso": p.enforce_sso,
                        "is_active": p.is_active,
                        "created_at": p.created_at,
                    }
                    for p in providers
                ]
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Crear proveedor SSO OIDC", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="sso_provider_create")
        provider = create_sso_provider(
            organization=request.organization,
            actor=request.user,
            data=request.data if isinstance(request.data, dict) else {},
        )
        return Response(
            {
                "provider": {
                    "id": str(provider.id),
                    "name": provider.name,
                    "issuer_url": provider.issuer_url,
                    "client_id": provider.client_id,
                    "allowed_domains": provider.allowed_domains,
                    "default_role": provider.default_role,
                    "jit_provisioning": provider.jit_provisioning,
                    "enforce_sso": provider.enforce_sso,
                    "is_active": provider.is_active,
                }
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationSSODetailView(APIView):
    """Elimina o actualiza un proveedor SSO OIDC."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Eliminar proveedor SSO OIDC", tags=["Security Hub"])
    def delete(self, request: Request, org_id, provider_id) -> Response:
        require_step_up(request, reason="sso_provider_delete")
        with tenant_transaction(request.organization.id):
            provider = (
                SSOProviderConfig.objects.for_organization(request.organization.id)
                .filter(id=provider_id)
                .first()
            )
            if provider is None:
                raise NotFound("Proveedor SSO no encontrado.")
            p_name = provider.name
            provider.delete()
            record_audit_event(
                "security.sso.deleted",
                organization=request.organization,
                actor=request.user,
                resource_type="sso_provider",
                resource_id=str(provider_id),
                metadata={"name": p_name},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationAPIKeyListCreateView(APIView):
    """Lista o emite API Keys con scopes granulares para la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        self.required_permission = "org:update" if self.request.method == "POST" else "org:read"
        return super().get_permissions()

    @extend_schema(summary="Listar API Keys de la organización", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        with tenant_transaction(request.organization.id):
            keys = list(
                OrganizationAPIKey.objects.for_organization(request.organization.id).order_by(
                    "-created_at"
                )
            )
        return Response(
            {
                "api_keys": [
                    {
                        "id": str(k.id),
                        "name": k.name,
                        "key_prefix": k.key_prefix,
                        "scopes": k.scopes,
                        "allowed_workflow_ids": k.allowed_workflow_ids,
                        "expires_at": k.expires_at,
                        "last_used_at": k.last_used_at,
                        "revoked_at": k.revoked_at,
                        "created_at": k.created_at,
                    }
                    for k in keys
                ],
                "available_scopes": sorted(ALL_PERMISSIONS),
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Crear API Key con scopes", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="api_key_create")
        name = str(request.data.get("name", "")).strip()
        if not name:
            raise ValidationError({"name": "El nombre de la API Key es obligatorio."})

        raw_scopes = request.data.get("scopes") or []
        if not isinstance(raw_scopes, list) or not raw_scopes:
            raise ValidationError({"scopes": "Debes seleccionar al menos un scope."})
        scopes = [str(s).strip() for s in raw_scopes]
        invalid_scopes = [s for s in scopes if s not in ALL_PERMISSIONS]
        if invalid_scopes:
            raise ValidationError({"scopes": f"Scopes inválidos: {', '.join(invalid_scopes)}"})

        allowed_workflow_ids = [
            str(w).strip()
            for w in (request.data.get("allowed_workflow_ids") or [])
            if str(w).strip()
        ]
        expires_at_raw = request.data.get("expires_at")
        expires_at = parse_datetime(str(expires_at_raw)) if expires_at_raw else None

        raw_key = f"nxf_live_{secrets.token_urlsafe(24)}"
        key_prefix = raw_key[:17]
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

        with tenant_transaction(request.organization.id):
            api_key = OrganizationAPIKey.objects.create(
                organization=request.organization,
                name=name,
                key_prefix=key_prefix,
                key_hash=key_hash,
                scopes=sorted(set(scopes)),
                allowed_workflow_ids=allowed_workflow_ids,
                created_by=request.user,
                expires_at=expires_at,
            )
            record_audit_event(
                "security.api_key.created",
                organization=request.organization,
                actor=request.user,
                resource_type="api_key",
                resource_id=str(api_key.id),
                metadata={"name": api_key.name, "scopes": api_key.scopes},
            )

        return Response(
            {
                "api_key": {
                    "id": str(api_key.id),
                    "name": api_key.name,
                    "key_prefix": api_key.key_prefix,
                    "scopes": api_key.scopes,
                    "allowed_workflow_ids": api_key.allowed_workflow_ids,
                    "expires_at": api_key.expires_at,
                    "created_at": api_key.created_at,
                },
                "raw_key": raw_key,
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationAPIKeyDetailView(APIView):
    """Revoca una API Key de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Revocar API Key", tags=["Security Hub"])
    def delete(self, request: Request, org_id, key_id) -> Response:
        require_step_up(request, reason="api_key_revoke")
        with tenant_transaction(request.organization.id):
            api_key = (
                OrganizationAPIKey.objects.for_organization(request.organization.id)
                .filter(id=key_id)
                .first()
            )
            if api_key is None:
                raise NotFound("API Key no encontrada.")
            if api_key.revoked_at is None:
                api_key.revoked_at = timezone.now()
                api_key.save(update_fields=["revoked_at", "updated_at"])
                record_audit_event(
                    "security.api_key.revoked",
                    organization=request.organization,
                    actor=request.user,
                    resource_type="api_key",
                    resource_id=str(api_key.id),
                    metadata={"name": api_key.name},
                )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationEgressListCreateView(APIView):
    """Lista la política y reglas Egress Firewall opt-in de la organización o agrega una regla."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        self.required_permission = "org:update" if self.request.method == "POST" else "org:read"
        return super().get_permissions()

    @extend_schema(summary="Listar reglas Egress Firewall", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        enabled = bool((request.organization.settings_json or {}).get("egress_allowlist_enabled"))
        with tenant_transaction(request.organization.id):
            rules = list(
                OrganizationEgressRule.objects.for_organization(request.organization.id).order_by(
                    "domain_pattern"
                )
            )
        return Response(
            {
                "egress_allowlist_enabled": enabled,
                "rules": [
                    {
                        "id": str(r.id),
                        "domain_pattern": r.domain_pattern,
                        "allowed_ports": r.allowed_ports,
                        "description": r.description,
                        "is_active": r.is_active,
                        "created_at": r.created_at,
                    }
                    for r in rules
                ],
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Agregar regla Egress Firewall", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="egress_rule_create")
        try:
            pattern = validate_domain_pattern(str(request.data.get("domain_pattern", "")))
        except ValueError as exc:
            raise ValidationError({"domain_pattern": str(exc)}) from exc

        raw_ports = request.data.get("allowed_ports") or [443]
        ports = [int(p) for p in raw_ports if 1 <= int(p) <= 65535]
        if not ports:
            ports = [443]

        with tenant_transaction(request.organization.id):
            if (
                OrganizationEgressRule.objects.for_organization(request.organization.id)
                .filter(domain_pattern=pattern)
                .exists()
            ):
                raise ValidationError({"domain_pattern": "Ya existe una regla para este dominio."})
            rule = OrganizationEgressRule.objects.create(
                organization=request.organization,
                domain_pattern=pattern,
                allowed_ports=sorted(set(ports)),
                description=str(request.data.get("description", "")).strip()[:255],
                is_active=True,
            )
            record_audit_event(
                "security.egress.rule_created",
                organization=request.organization,
                actor=request.user,
                resource_type="egress_rule",
                resource_id=str(rule.id),
                metadata={"domain_pattern": rule.domain_pattern, "ports": rule.allowed_ports},
            )
        return Response(
            {
                "rule": {
                    "id": str(rule.id),
                    "domain_pattern": rule.domain_pattern,
                    "allowed_ports": rule.allowed_ports,
                    "description": rule.description,
                    "is_active": rule.is_active,
                }
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationEgressPolicyView(APIView):
    """Activa o desactiva el modo Egress Allowlist opt-in para la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Actualizar política Egress Firewall", tags=["Security Hub"])
    def patch(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="egress_policy_update")
        enabled = bool(request.data.get("egress_allowlist_enabled", False))
        org = request.organization
        settings_json = dict(org.settings_json or {})
        settings_json["egress_allowlist_enabled"] = enabled
        org.settings_json = settings_json
        org.save(update_fields=["settings_json", "updated_at"])
        record_audit_event(
            "security.egress.policy_updated",
            organization=org,
            actor=request.user,
            resource_type="organization",
            resource_id=str(org.id),
            metadata={"egress_allowlist_enabled": enabled},
        )
        return Response({"egress_allowlist_enabled": enabled}, status=status.HTTP_200_OK)


class OrganizationEgressDetailView(APIView):
    """Elimina una regla Egress Firewall."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Eliminar regla Egress Firewall", tags=["Security Hub"])
    def delete(self, request: Request, org_id, rule_id) -> Response:
        require_step_up(request, reason="egress_rule_delete")
        with tenant_transaction(request.organization.id):
            rule = (
                OrganizationEgressRule.objects.for_organization(request.organization.id)
                .filter(id=rule_id)
                .first()
            )
            if rule is None:
                raise NotFound("Regla Egress no encontrada.")
            pattern = rule.domain_pattern
            rule.delete()
            record_audit_event(
                "security.egress.rule_deleted",
                organization=request.organization,
                actor=request.user,
                resource_type="egress_rule",
                resource_id=str(rule_id),
                metadata={"domain_pattern": pattern},
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationKMSStatusView(APIView):
    """Consulta el estado del Envelope Encryption (DEK por tenant) y proveedor KMS activo."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:read"

    @extend_schema(summary="Estado de cifrado KMS y DEK del tenant", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        provider = get_key_provider()
        with tenant_transaction(request.organization.id):
            envelopes = list(
                OrganizationKeyEnvelope.objects.for_organization(request.organization.id).order_by(
                    "-key_version"
                )
            )
            if not envelopes:
                get_or_create_active_envelope(request.organization, provider=provider)
                envelopes = list(
                    OrganizationKeyEnvelope.objects.for_organization(
                        request.organization.id
                    ).order_by("-key_version")
                )
        return Response(
            {
                "active_provider": provider.provider_name,
                "active_kek_key_id": provider.active_key_id,
                "envelopes": [
                    {
                        "id": str(e.id),
                        "key_version": e.key_version,
                        "kms_provider": e.kms_provider,
                        "kek_key_id": e.kek_key_id,
                        "status": e.status,
                        "rotated_at": e.rotated_at,
                        "revoked_at": e.revoked_at,
                        "created_at": e.created_at,
                    }
                    for e in envelopes
                ],
            },
            status=status.HTTP_200_OK,
        )


class OrganizationKMSRotateView(APIView):
    """Rota la DEK activa de la organización generando una nueva versión."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Rotar DEK de la organización", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="kms_rotate")
        try:
            envelope = rotate_org_dek(request.organization, actor=request.user)
        except ValueError as exc:
            raise ValidationError({"kms": str(exc)}) from exc
        return Response(
            {
                "envelope": {
                    "id": str(envelope.id),
                    "key_version": envelope.key_version,
                    "kms_provider": envelope.kms_provider,
                    "kek_key_id": envelope.kek_key_id,
                    "status": envelope.status,
                }
            },
            status=status.HTTP_200_OK,
        )


class OrganizationKMSShredView(APIView):
    """Ejecuta crypto-shredding destruyendo todas las DEKs de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:assign_owner"

    @extend_schema(summary="Crypto-shredding de DEK de la organización", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="kms_crypto_shred")
        if str(request.data.get("confirm", "")).strip() != "CRYPTO_SHRED":
            raise ValidationError(
                {"confirm": "Debes confirmar exactamente con 'CRYPTO_SHRED' para continuar."}
            )
        revoked_count = crypto_shred_organization(request.organization, actor=request.user)
        return Response({"revoked_envelopes": revoked_count}, status=status.HTTP_200_OK)


class OrganizationSIEMListCreateView(APIView):
    """Lista o registra conectores de exportación SIEM."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]

    def get_permissions(self):
        self.required_permission = "org:update" if self.request.method == "POST" else "audit:read"
        return super().get_permissions()

    @extend_schema(summary="Listar conectores SIEM", tags=["Security Hub"])
    def get(self, request: Request, org_id) -> Response:
        with tenant_transaction(request.organization.id):
            configs = list(
                SIEMExportConfig.objects.for_organization(request.organization.id).order_by(
                    "-created_at"
                )
            )
        return Response(
            {"siem_configs": SIEMExportConfigSerializer(configs, many=True).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(summary="Crear conector SIEM", tags=["Security Hub"])
    def post(self, request: Request, org_id) -> Response:
        require_step_up(request, reason="siem_create")
        serializer = SIEMExportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        config = create_siem_config(
            organization=request.organization,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(
            {"siem_config": SIEMExportConfigSerializer(config).data},
            status=status.HTTP_201_CREATED,
        )


class OrganizationSIEMDetailView(APIView):
    """Elimina un conector SIEM de la organización."""

    permission_classes = [IsAuthenticated, HasOrganizationPermission]
    required_permission = "org:update"

    @extend_schema(summary="Eliminar conector SIEM", tags=["Security Hub"])
    def delete(self, request: Request, org_id, config_id) -> Response:
        require_step_up(request, reason="siem_delete")
        with tenant_transaction(request.organization.id):
            config = (
                SIEMExportConfig.objects.for_organization(request.organization.id)
                .filter(id=config_id)
                .first()
            )
            if config is None:
                raise NotFound("Conector SIEM no encontrado.")
            delete_siem_config(
                organization=request.organization,
                actor=request.user,
                config=config,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
