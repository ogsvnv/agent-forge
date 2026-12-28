"""Link workflow runs to projects and persist employee prompts and results."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0001_initial"),
        ("workflows", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="workflowrun",
            name="project",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="workflow_run",
                to="projects.project",
            ),
        ),
        migrations.AddField(
            model_name="workflowstep",
            name="prompt",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="workflowstep",
            name="base_branch",
            field=models.CharField(default="main", max_length=255),
        ),
        migrations.AddField(
            model_name="workflowstep",
            name="result",
            field=models.TextField(blank=True),
        ),
    ]
