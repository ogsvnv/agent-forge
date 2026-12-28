"""Remove placeholder employees from existing project stage assignments."""

from django.db import migrations


def clear_template_assignments(apps, schema_editor):
    project_stage_model = apps.get_model("projects", "ProjectStage")
    project_stage_model.objects.filter(responsible_agent__is_hired=False).update(
        responsible_agent=None
    )


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0006_agentposition_dictionary"),
        ("projects", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(clear_template_assignments, migrations.RunPython.noop),
    ]
