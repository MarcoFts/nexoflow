"""Comando de auditoría para verificar PostgreSQL RLS en tablas multi-tenant."""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

TENANT_RLS_TABLES: tuple[str, ...] = (
    "audit_auditlog",
    "audit_siemexportconfig",
    "identity_ssoproviderconfig",
    "organizations_organizationkeyenvelope",
    "organizations_organizationapikey",
    "workflows_workflow",
    "workflows_workflowversion",
    "workflows_workflowschedule",
    "workflows_workflowtestcase",
    "workflows_workflowtestrun",
    "execution_workflowexecution",
    "execution_nodeexecution",
    "execution_deadletterevent",
    "integrations_integration",
    "integrations_webhookendpoint",
    "integrations_webhookdeliverylog",
    "integrations_organizationegressrule",
    "intelligence_aiproviderconfig",
    "intelligence_prompttemplate",
    "intelligence_aiusagelog",
    "intelligence_airoutingpolicy",
    "data_engine_datapipeline",
    "data_engine_datapipelinerun",
    "notifications_approvalrequest",
    "notifications_notification",
    "notifications_signedapprovaltoken",
    "billing_subscription",
    "billing_usagerecord",
)


class Command(BaseCommand):
    """Verifica que las 17 tablas multi-tenant tengan ENABLE y FORCE ROW LEVEL SECURITY."""

    help = "Audita PostgreSQL Row-Level Security (RLS) en todas las tablas de organización."

    def handle(self, *args, **options) -> None:
        """Ejecuta la auditoría contra catálogos pg_class y pg_policies."""
        if connection.vendor != "postgresql":
            raise CommandError("verify_rls solo puede ejecutarse contra PostgreSQL.")

        failures: list[str] = []
        with connection.cursor() as cursor:
            for table in TENANT_RLS_TABLES:
                cursor.execute(
                    """
                    SELECT c.relrowsecurity, c.relforcerowsecurity,
                           (SELECT COUNT(*) FROM pg_policies p
                            WHERE p.schemaname = 'public' AND p.tablename = c.relname)
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relname = %s;
                    """,
                    [table],
                )
                row = cursor.fetchone()
                if row is None:
                    failures.append(f"{table}: tabla inexistente")
                    continue
                rls_enabled, rls_forced, policy_count = row
                if not rls_enabled or not rls_forced or policy_count < 1:
                    failures.append(
                        f"{table}: rls={rls_enabled}, force={rls_forced}, policies={policy_count}"
                    )

        if failures:
            raise CommandError("Fallo de auditoría RLS:\n- " + "\n- ".join(failures))

        self.stdout.write(
            self.style.SUCCESS(
                f"Auditoría RLS OK: {len(TENANT_RLS_TABLES)} tablas verificadas "
                "con ENABLE + FORCE ROW LEVEL SECURITY y políticas activas."
            )
        )
