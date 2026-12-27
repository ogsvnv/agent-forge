"""Workflow application configuration."""

from django.apps import AppConfig


class WorkflowsConfig(AppConfig):
    """Register workflow event handlers with Celery."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "workflows"

    def ready(self) -> None:
        from workflows import signals  # noqa: F401
