"""Add project types and reusable project context fields."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0007_projectmemory"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="project_type",
            field=models.CharField(
                choices=[("github", "GitHub"), ("universal", "Универсальный")],
                default="github",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="direction",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="project",
            name="goal",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="expected_result",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="success_criteria",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="initial_context",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="constraints",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="reference_materials",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="project",
            name="instructions",
            field=models.TextField(blank=True),
        ),
    ]
