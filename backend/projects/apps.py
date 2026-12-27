"""Project management application configuration."""

from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    """Application configuration for projects and their lifecycle stages."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "projects"
