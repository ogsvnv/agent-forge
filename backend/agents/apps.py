"""Agent directory application configuration."""

from django.apps import AppConfig


class AgentsConfig(AppConfig):
    """Application configuration for AI employee profiles."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "agents"
