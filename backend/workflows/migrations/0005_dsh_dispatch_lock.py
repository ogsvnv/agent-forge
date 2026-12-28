"""Create the singleton lock row used for DSH capacity reservations."""

from django.db import migrations, models


def create_dispatch_lock(apps, schema_editor):
    lock_model = apps.get_model("workflows", "WorkflowDispatchLock")
    lock_model.objects.using(schema_editor.connection.alias).get_or_create(pk=1)


def delete_dispatch_lock(apps, schema_editor):
    lock_model = apps.get_model("workflows", "WorkflowDispatchLock")
    lock_model.objects.using(schema_editor.connection.alias).filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0004_projecttask_link"),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkflowDispatchLock",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(
                        default=1,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
            ],
            options={
                "verbose_name": "Блокировка диспетчера DSH",
                "verbose_name_plural": "Блокировки диспетчера DSH",
            },
        ),
        migrations.RunPython(create_dispatch_lock, delete_dispatch_lock),
    ]
