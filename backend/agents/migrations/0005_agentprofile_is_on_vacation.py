"""Add vacation availability state to AI employees."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0004_director_and_employee_instructions"),
    ]

    operations = [
        migrations.AddField(
            model_name="agentprofile",
            name="is_on_vacation",
            field=models.BooleanField(default=False),
        ),
    ]
