"""Add explicit employee membership to projects."""

from django.db import migrations, models
import django.db.models.deletion


def populate_existing_project_teams(apps, schema_editor):
    Project = apps.get_model("projects", "Project")
    AgentProfile = apps.get_model("agents", "AgentProfile")
    through = Project._meta.get_field("team_members").remote_field.through
    employees = list(
        AgentProfile.objects.filter(is_hired=True, is_active=True).values_list("pk", flat=True)
    )
    through.objects.bulk_create(
        [
            through(project_id=project_id, agentprofile_id=employee_id)
            for project_id in Project.objects.values_list("pk", flat=True)
            for employee_id in employees
        ],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0006_agentposition_dictionary"),
        ("projects", "0004_delete_projectstage"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="team_members",
            field=models.ManyToManyField(
                blank=True,
                related_name="projects",
                to="agents.agentprofile",
                verbose_name="Сотрудники проекта",
            ),
        ),
        migrations.RunPython(populate_existing_project_teams, migrations.RunPython.noop),
    ]
