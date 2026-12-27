"""Create bootstrap lock and persistent audit log."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def create_bootstrap_state(apps, schema_editor):
    bootstrap_state = apps.get_model("accounts", "BootstrapState")
    bootstrap_state.objects.using(schema_editor.connection.alias).get_or_create(
        key="initial-admin"
    )


def remove_bootstrap_state(apps, schema_editor):
    bootstrap_state = apps.get_model("accounts", "BootstrapState")
    bootstrap_state.objects.using(schema_editor.connection.alias).filter(
        key="initial-admin"
    ).delete()


class Migration(migrations.Migration):
    initial = True

    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="BootstrapState",
            fields=[
                ("key", models.CharField(max_length=32, primary_key=True, serialize=False)),
            ],
            options={
                "verbose_name": "Состояние первичной настройки",
                "verbose_name_plural": "Состояние первичной настройки",
            },
        ),
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("action", models.CharField(max_length=64, verbose_name="Действие")),
                (
                    "target_type",
                    models.CharField(blank=True, max_length=100, verbose_name="Тип объекта"),
                ),
                (
                    "target_id",
                    models.CharField(blank=True, max_length=100, verbose_name="Объект"),
                ),
                (
                    "message",
                    models.CharField(blank=True, max_length=255, verbose_name="Описание"),
                ),
                (
                    "ip_address",
                    models.GenericIPAddressField(blank=True, null=True, verbose_name="IP-адрес"),
                ),
                (
                    "user_agent",
                    models.CharField(blank=True, max_length=512, verbose_name="Браузер"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="Дата и время"),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="audit_entries",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Пользователь",
                    ),
                ),
            ],
            options={
                "verbose_name": "Запись журнала",
                "verbose_name_plural": "Журнал действий",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddIndex(
            model_name="auditlog",
            index=models.Index(fields=["-created_at"], name="accounts_audit_created_idx"),
        ),
        migrations.AddIndex(
            model_name="auditlog",
            index=models.Index(fields=["action", "-created_at"], name="accounts_audit_action_idx"),
        ),
        migrations.RunPython(create_bootstrap_state, remove_bootstrap_state),
    ]
