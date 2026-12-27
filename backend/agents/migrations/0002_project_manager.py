"""Add the Project Manager to the default AI employee roster."""

from django.db import migrations


def add_project_manager(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    agent_model.objects.get_or_create(
        slug="project-manager",
        defaults={
            "name": "Project Manager",
            "initials": "PM",
            "role": "Менеджер проектов",
            "sort_order": 5,
            "is_active": True,
        },
    )


def remove_project_manager(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    agent_model.objects.filter(slug="project-manager").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(add_project_manager, remove_project_manager),
    ]
