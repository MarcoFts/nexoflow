"""Migración para habilitar Row-Level Security (RLS) en AIRoutingPolicy."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en intelligence_airoutingpolicy."""

    dependencies = [
        ("intelligence", "0003_aiproviderconfig_pii_protection_mode_and_more"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("intelligence_airoutingpolicy"),
            reverse_sql=disable_tenant_rls_sql("intelligence_airoutingpolicy"),
        ),
    ]
