"""Migración para habilitar Row-Level Security (RLS) en integrations_organizationegressrule."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS en reglas Egress Firewall por organización."""

    dependencies = [
        ("integrations", "0003_organizationegressrule"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("integrations_organizationegressrule"),
            reverse_sql=disable_tenant_rls_sql("integrations_organizationegressrule"),
        ),
    ]
