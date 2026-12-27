"""Create the initial AI employee roster."""

from django.db import migrations, models


DEFAULT_AGENTS = (
    {
        "slug": "architect",
        "name": "Architect",
        "initials": "AR",
        "role": "Архитектор",
        "sort_order": 10,
    },
    {
        "slug": "developer",
        "name": "Developer",
        "initials": "DV",
        "role": "Python-разработчик",
        "sort_order": 20,
    },
    {
        "slug": "reviewer",
        "name": "Reviewer",
        "initials": "RV",
        "role": "Code Reviewer",
        "sort_order": 30,
    },
    {
        "slug": "tester",
        "name": "QA Engineer",
        "initials": "QA",
        "role": "Тестировщик",
        "sort_order": 40,
    },
    {
        "slug": "release",
        "name": "Release Manager",
        "initials": "RM",
        "role": "Координатор релизов",
        "sort_order": 50,
    },
)


def create_default_agents(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    for agent in DEFAULT_AGENTS:
        agent_model.objects.get_or_create(slug=agent["slug"], defaults=agent)


def remove_default_agents(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    agent_model.objects.filter(slug__in=[agent["slug"] for agent in DEFAULT_AGENTS]).delete()


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="AgentProfile",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("slug", models.SlugField(max_length=32, unique=True)),
                ("name", models.CharField(max_length=80)),
                ("initials", models.CharField(max_length=4)),
                ("role", models.CharField(max_length=100)),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "AI-сотрудник",
                "verbose_name_plural": "AI-сотрудники",
                "ordering": ("sort_order", "name"),
            },
        ),
        migrations.RunPython(create_default_agents, remove_default_agents),
    ]
