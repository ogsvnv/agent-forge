"""Health app configuration."""

from django.apps import AppConfig


class HealthConfig(AppConfig):
    """Application configuration for service health checks."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "health"
