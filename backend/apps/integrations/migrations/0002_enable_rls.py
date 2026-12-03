"""Migración para habilitar Row-Level Security (RLS) en integrations."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en integrations."""

    dependencies = [
        ("integrations", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("integrations_integration"),
            reverse_sql=disable_tenant_rls_sql("integrations_integration"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("integrations_webhookendpoint"),
            reverse_sql=disable_tenant_rls_sql("integrations_webhookendpoint"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("integrations_webhookdeliverylog"),
            reverse_sql=disable_tenant_rls_sql("integrations_webhookdeliverylog"),
        ),
    ]
