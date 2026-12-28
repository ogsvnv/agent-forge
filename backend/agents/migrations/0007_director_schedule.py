"""Add configurable scheduling state for the company director."""

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0006_agentposition_dictionary"),
    ]

    operations = [
        migrations.AddField(
            model_name="agentprofile",
            name="director_enabled",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="director_interval_minutes",
            field=models.PositiveSmallIntegerField(
                default=15,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(1440),
                ],
            ),
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="director_last_run_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
