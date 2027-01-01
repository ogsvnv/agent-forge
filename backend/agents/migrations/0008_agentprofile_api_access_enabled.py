from django.db import migrations, models


def preserve_existing_api_access(apps, schema_editor):
    AgentProfile = apps.get_model("agents", "AgentProfile")
    AgentProfile.objects.exclude(chat_api_token="").filter(user__isnull=False).update(
        api_access_enabled=True
    )


class Migration(migrations.Migration):
    dependencies = [("agents", "0007_agentprofile_chat_api_token_agentprofile_user")]

    operations = [
        migrations.AddField(
            model_name="agentprofile",
            name="api_access_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(preserve_existing_api_access, migrations.RunPython.noop),
    ]
