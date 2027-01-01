"""Create and schedule a workflow when a new project is saved."""

import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from projects.models import Project

logger = logging.getLogger(__name__)


def _schedule_project_dispatch() -> None:
    """Kick the dispatcher after the project transaction has committed."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    try:
        dispatch_project_workflows.delay()
    except Exception:
        # Celery Beat retries dispatch if the broker is temporarily unavailable.
        logger.exception("Unable to schedule workflow dispatch after project creation")


@receiver(post_save, sender=Project, dispatch_uid="projects.create_initial_workflow")
def create_project_workflow(sender, instance, created, raw=False, **kwargs):
    """Persist a project workflow once and schedule its first employee assignment."""
    if raw or not created or instance.project_type != Project.Type.GITHUB:
        return
    from workflows.models import WorkflowRun  # noqa: PLC0415

    WorkflowRun.objects.create(
        project=instance,
        title=f"Разработка проекта: {instance.name}"[:200],
    )
    transaction.on_commit(_schedule_project_dispatch)
