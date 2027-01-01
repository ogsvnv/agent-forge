"""Create project-scoped memory records with approval and ownership metadata."""

# ruff: noqa: I001

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0007_agentprofile_chat_api_token_agentprofile_user"),
        ("projects", "0006_project_github_ssh_private_key_project_github_token"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProjectMemory",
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
                ("title", models.CharField(max_length=180, verbose_name="Заголовок")),
                ("content", models.TextField(verbose_name="Содержание")),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("architecture", "Архитектура"),
                            ("decision", "Архитектурное решение"),
                            ("convention", "Правило разработки"),
                            ("issue", "Известная проблема"),
                            ("experience", "Опыт выполнения"),
                        ],
                        default="experience",
                        max_length=24,
                        verbose_name="Тип знания",
                    ),
                ),
                ("tags", models.JSONField(blank=True, default=list, verbose_name="Теги")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Черновик"),
                            ("approved", "Утверждено"),
                            ("archived", "Архив"),
                        ],
                        default="draft",
                        max_length=12,
                        verbose_name="Статус",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "approved_by_agent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_approved",
                        to="agents.agentprofile",
                        verbose_name="Утвердил (сотрудник)",
                    ),
                ),
                (
                    "approved_by_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_approved",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Утвердил (пользователь)",
                    ),
                ),
                (
                    "created_by_agent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_created",
                        to="agents.agentprofile",
                        verbose_name="Автор (сотрудник)",
                    ),
                ),
                (
                    "created_by_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_created",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Автор (пользователь)",
                    ),
                ),
                (
                    "project",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="memories",
                        to="projects.project",
                        verbose_name="Проект",
                    ),
                ),
                (
                    "updated_by_agent",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_updated",
                        to="agents.agentprofile",
                        verbose_name="Изменил (сотрудник)",
                    ),
                ),
                (
                    "updated_by_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="project_memories_updated",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="Изменил (пользователь)",
                    ),
                ),
            ],
            options={
                "verbose_name": "Запись памяти проекта",
                "verbose_name_plural": "Память проектов",
                "ordering": ("-updated_at", "-created_at"),
            },
        ),
        migrations.AddIndex(
            model_name="projectmemory",
            index=models.Index(
                fields=["project", "status", "-updated_at"],
                name="proj_memory_proj_stat_upd_idx",
            ),
        ),
    ]
