from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("projects", "0008_project_type_and_context"),
    ]

    operations = [
        migrations.AddField(
            model_name="projecttask",
            name="scheduled_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
