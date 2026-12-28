"""Add reusable positions and map system workflow profiles to them."""

# ruff: noqa: I001

import django.db.models.deletion
import django.db.models.functions
from django.db import migrations, models  # noqa: I001


WORKFLOW_POSITION_SLUGS = {
    "project-manager": "project-manager",
    "architect": "architect",
    "developer": "developer",
    "reviewer": "reviewer",
    "tester": "tester",
    "release": "release",
}


def create_positions(apps, schema_editor):
    position_model = apps.get_model("agents", "AgentPosition")
    profile_model = apps.get_model("agents", "AgentProfile")
    canonical_positions = {}

    for slug, workflow_key in WORKFLOW_POSITION_SLUGS.items():
        profile = profile_model.objects.filter(slug=slug).first()
        if profile is None or not profile.role.strip():
            continue
        position, _ = position_model.objects.get_or_create(
            name__iexact=profile.role.strip(),
            defaults={
                "name": profile.role.strip(),
                "workflow_key": workflow_key,
            },
        )
        if position.workflow_key != workflow_key:
            position.workflow_key = workflow_key
            position.save(update_fields=("workflow_key",))
        canonical_positions[slug] = position

    for profile in profile_model.objects.all().iterator():
        position = canonical_positions.get(profile.slug)
        if position is None:
            name = (profile.role or profile.name).strip()
            position, _ = position_model.objects.get_or_create(
                name__iexact=name,
                defaults={"name": name},
            )
        profile_model.objects.filter(pk=profile.pk).update(position=position)


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0005_agentprofile_is_on_vacation"),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentPosition",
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
                ("name", models.CharField(max_length=100)),
                (
                    "workflow_key",
                    models.CharField(blank=True, max_length=40, null=True, unique=True),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name": "Должность",
                "verbose_name_plural": "Должности",
                "ordering": ("name",),
            },
        ),
        migrations.AddConstraint(
            model_name="agentposition",
            constraint=models.UniqueConstraint(
                django.db.models.functions.Lower("name"),
                name="uniq_agent_position_name_ci",
            ),
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="position",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="employees",
                to="agents.agentposition",
            ),
        ),
        migrations.RunPython(create_positions, migrations.RunPython.noop),
    ]
