"""Migración para habilitar Row-Level Security (RLS) en audit_auditlog."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en audit_auditlog."""

    dependencies = [
        ("audit", "0002_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("audit_auditlog", allow_null_org=True),
            reverse_sql=disable_tenant_rls_sql("audit_auditlog"),
        ),
    ]
