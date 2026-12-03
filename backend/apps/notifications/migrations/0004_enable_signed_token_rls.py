"""Migración para habilitar Row-Level Security (RLS) en SignedApprovalToken."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en notifications_signedapprovaltoken."""

    dependencies = [
        ("notifications", "0003_approvalrequest_decisions_json_and_more"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("notifications_signedapprovaltoken"),
            reverse_sql=disable_tenant_rls_sql("notifications_signedapprovaltoken"),
        ),
    ]
