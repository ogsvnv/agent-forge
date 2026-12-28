"""Persist DSH worker ownership and liveness."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0002_project_workflow"),
    ]

    operations = [
        migrations.AddField(
            model_name="workflowstep",
            name="worker_id",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="workflowstep",
            name="heartbeat_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
