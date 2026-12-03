"""Migración para habilitar RLS en OrganizationKeyEnvelope y OrganizationAPIKey."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en tablas KMS y API Keys."""

    dependencies = [
        ("organizations", "0002_organizationapikey_organizationkeyenvelope"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("organizations_organizationkeyenvelope"),
            reverse_sql=disable_tenant_rls_sql("organizations_organizationkeyenvelope"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("organizations_organizationapikey"),
            reverse_sql=disable_tenant_rls_sql("organizations_organizationapikey"),
        ),
    ]
