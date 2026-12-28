"""Merge the independent chat-message and DSH workflow migration branches."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("workflows", "0004_chatmessage"),
        ("workflows", "0005_dsh_dispatch_lock"),
    ]

    operations = []
