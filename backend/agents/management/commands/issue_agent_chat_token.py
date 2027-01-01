"""Issue (or rotate) the office chat API token for an agent profile."""

import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from agents.models import AgentProfile


class Command(BaseCommand):
    help = "Issue a chat API token for an agent profile (prints it once)."

    def add_arguments(self, parser):
        parser.add_argument("slug", help="Agent profile slug, e.g. employee")

    def handle(self, *args, slug, **options):
        try:
            profile = AgentProfile.objects.get(slug=slug)
        except AgentProfile.DoesNotExist as exc:
            raise CommandError(f"No agent profile with slug {slug!r}.") from exc

        user_model = get_user_model()
        user, _ = user_model.objects.get_or_create(
            username=slug,
            defaults={"is_active": True},
        )
        user.is_active = True
        user.set_unusable_password()
        user.save(update_fields=("is_active", "password"))

        profile.user = user
        profile.chat_api_token = secrets.token_urlsafe(32)
        profile.api_access_enabled = True
        profile.save(update_fields=("user", "chat_api_token", "api_access_enabled", "updated_at"))
        self.stdout.write(profile.chat_api_token)
