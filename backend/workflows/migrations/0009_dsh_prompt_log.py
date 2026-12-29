"""Store the exact prompts submitted to each DSH session."""

import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0008_alter_workflowevent_step_workflowtask_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="DshPromptLog",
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
                ("session_id", models.CharField(max_length=255)),
                ("attempt_id", models.CharField(max_length=64)),
                ("worker_id", models.CharField(max_length=120)),
                (
                    "prompt_type",
                    models.CharField(
                        choices=[("task", "Основное задание"), ("resume", "Продолжение сессии")],
                        max_length=12,
                    ),
                ),
                ("prompt", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "step",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="dsh_prompts",
                        to="workflows.workflowstep",
                    ),
                ),
            ],
            options={
                "verbose_name": "Промпт DSH",
                "verbose_name_plural": "Журнал промптов DSH",
                "ordering": ("-created_at",),
            },
        ),
        migrations.AddConstraint(
            model_name="dshpromptlog",
            constraint=models.UniqueConstraint(
                fields=("step", "attempt_id"),
                name="uniq_dsh_prompt_step_attempt",
            ),
        ),
        migrations.AddIndex(
            model_name="dshpromptlog",
            index=models.Index(
                fields=["step", "-created_at"],
                name="dsh_prompt_step_created_idx",
            ),
        ),
    ]
