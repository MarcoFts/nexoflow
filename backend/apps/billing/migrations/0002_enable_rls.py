"""Migración para habilitar Row-Level Security (RLS) en billing."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en billing."""

    dependencies = [
        ("billing", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("billing_subscription"),
            reverse_sql=disable_tenant_rls_sql("billing_subscription"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("billing_usagerecord"),
            reverse_sql=disable_tenant_rls_sql("billing_usagerecord"),
        ),
    ]
