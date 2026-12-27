"""Create durable workflow execution and event records."""

import uuid

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("agents", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkflowRun",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("title", models.CharField(max_length=200)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "В очереди"),
                            ("running", "Выполняется"),
                            ("waiting", "Ожидает"),
                            ("succeeded", "Завершён"),
                            ("failed", "Ошибка"),
                            ("cancelled", "Отменён"),
                        ],
                        default="queued",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Запуск workflow",
                "verbose_name_plural": "Запуски workflow",
                "ordering": ("-created_at",),
            },
        ),
        migrations.CreateModel(
            name="WorkflowStep",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("key", models.SlugField(max_length=40)),
                ("title", models.CharField(max_length=200)),
                ("last_message", models.TextField(blank=True)),
                ("sequence", models.PositiveSmallIntegerField(default=0)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "В очереди"),
                            ("running", "Выполняется"),
                            ("review", "На ревью"),
                            ("waiting", "Ожидает подтверждения"),
                            ("succeeded", "Завершён"),
                            ("failed", "Ошибка"),
                            ("cancelled", "Отменён"),
                        ],
                        default="queued",
                        max_length=16,
                    ),
                ),
                ("celery_task_id", models.CharField(blank=True, max_length=255)),
                ("dsh_session_id", models.CharField(blank=True, max_length=255)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "agent",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="steps",
                        to="agents.agentprofile",
                    ),
                ),
                (
                    "run",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="steps",
                        to="workflows.workflowrun",
                    ),
                ),
            ],
            options={
                "verbose_name": "Этап workflow",
                "verbose_name_plural": "Этапы workflow",
                "ordering": ("sequence", "created_at"),
            },
        ),
        migrations.CreateModel(
            name="WorkflowEvent",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("celery", "Celery"),
                            ("dsh", "DSH"),
                            ("system", "Система"),
                        ],
                        max_length=12,
                    ),
                ),
                ("event_type", models.CharField(max_length=80)),
                ("message", models.TextField(blank=True)),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("external_id", models.CharField(blank=True, max_length=255, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "step",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="events",
                        to="workflows.workflowstep",
                    ),
                ),
            ],
            options={
                "verbose_name": "Событие workflow",
                "verbose_name_plural": "События workflow",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddConstraint(
            model_name="workflowstep",
            constraint=models.UniqueConstraint(
                fields=("run", "key"),
                name="uniq_workflow_step_key",
            ),
        ),
        migrations.AddConstraint(
            model_name="workflowstep",
            constraint=models.UniqueConstraint(
                condition=Q(status__in=("queued", "running", "review", "waiting")),
                fields=("agent",),
                name="uniq_active_step_per_agent",
            ),
        ),
        migrations.AddConstraint(
            model_name="workflowevent",
            constraint=models.UniqueConstraint(
                condition=Q(external_id__isnull=False),
                fields=("source", "external_id"),
                name="uniq_workflow_event_external_id",
            ),
        ),
    ]
