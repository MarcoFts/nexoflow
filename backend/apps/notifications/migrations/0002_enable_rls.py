"""Migración para habilitar Row-Level Security (RLS) en notifications."""

from django.db import migrations

from apps.core.rls import disable_tenant_rls_sql, enable_tenant_rls_sql


class Migration(migrations.Migration):
    """Habilita y fuerza aislamiento RLS por organización en notifications."""

    dependencies = [
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("notifications_approvalrequest"),
            reverse_sql=disable_tenant_rls_sql("notifications_approvalrequest"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls_sql("notifications_notification"),
            reverse_sql=disable_tenant_rls_sql("notifications_notification"),
        ),
    ]
