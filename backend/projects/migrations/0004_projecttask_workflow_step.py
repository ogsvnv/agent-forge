"""Link company tasks to the workflow step that performs them."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0003_projecttask"),
        ("workflows", "0002_project_workflow"),
    ]

    operations = [
        migrations.AddField(
            model_name="projecttask",
            name="workflow_step",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="project_task",
                to="workflows.workflowstep",
            ),
        ),
    ]
