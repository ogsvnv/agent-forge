"""Track whether a workflow workspace was successfully cleaned."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0006_merge_chatmessage_dsh_dispatch"),
    ]

    operations = [
        migrations.AddField(
            model_name="workflowstep",
            name="workspace_cleaned_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
