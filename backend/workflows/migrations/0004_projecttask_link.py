"""Link company-wide tasks to their DSH workflow step."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0003_projecttask"),
        ("workflows", "0003_dsh_worker_api"),
    ]

    operations = [
        migrations.AddField(
            model_name="workflowstep",
            name="task",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="workflow_step",
                to="projects.projecttask",
            ),
        ),
    ]
