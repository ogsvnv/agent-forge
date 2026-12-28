"""Periodic director orchestration for projects without company tasks."""

import logging
from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from agents.models import AgentProfile

logger = logging.getLogger(__name__)

DIRECTOR_SLUG = "director"
ELIGIBLE_PROJECT_STATUSES = ("planned", "active", "on_hold")
STEP_TO_TASK_STATUS = {
    "queued": "pending",
    "running": "in_progress",
    "review": "in_progress",
    "waiting": "blocked",
    "succeeded": "completed",
    "failed": "blocked",
    "cancelled": "blocked",
}


def _claim_director_cycle() -> tuple[bool, str | None]:
    """Atomically claim a due director cycle and persist its start time."""
    with transaction.atomic():
        director = AgentProfile.objects.select_for_update().filter(slug=DIRECTOR_SLUG).first()
        if director is None or not director.is_active:
            return False, "director_unavailable"
        if not director.director_enabled:
            return False, "disabled"

        now = timezone.now()
        if director.director_last_run_at:
            due_at = director.director_last_run_at + timedelta(
                minutes=director.director_interval_minutes
            )
            if now < due_at:
                return False, "not_due"

        director.director_last_run_at = now
        director.save(update_fields=("director_last_run_at", "updated_at"))
        return True, None


def _dispatch_intake_step(step_id: str) -> None:
    """Send a newly assigned intake step through the existing DSH dispatcher."""
    from workflows.orchestration import _dispatch_step  # noqa: PLC0415

    _dispatch_step(step_id)


def _create_initial_project_task(project_id) -> bool:
    """Create one visible task linked to the project's existing intake execution."""
    from projects.models import Project, ProjectTask  # noqa: PLC0415
    from workflows.models import WorkflowRun, WorkflowStep  # noqa: PLC0415
    from workflows.orchestration import ensure_initial_intake_step  # noqa: PLC0415

    project = Project.objects.filter(
        pk=project_id,
        status__in=ELIGIBLE_PROJECT_STATUSES,
    ).first()
    if project is None:
        return False

    run, _ = WorkflowRun.objects.get_or_create(
        project=project,
        defaults={"title": f"Разработка проекта: {project.name}"[:200]},
    )
    step_id = ensure_initial_intake_step(str(run.pk))
    if step_id is None:
        return False

    with transaction.atomic():
        locked_project = (
            Project.objects.select_for_update()
            .filter(pk=project_id, status__in=ELIGIBLE_PROJECT_STATUSES)
            .first()
        )
        if locked_project is None or ProjectTask.objects.filter(project=locked_project).exists():
            return False

        step = (
            WorkflowStep.objects.select_related("agent", "agent__position")
            .filter(pk=step_id, key="intake")
            .first()
        )
        if step is None or step.agent.position_id is None:
            return False

        task_status = STEP_TO_TASK_STATUS.get(step.status, "pending")
        ProjectTask.objects.create(
            project=locked_project,
            title="Приём и уточнение задачи",
            description=(
                f"Первичный приём и уточнение проекта «{locked_project.name}».\n\n"
                f"{locked_project.description}"
            )[:5000],
            position=step.agent.position,
            executor=step.agent,
            workflow_step=step,
            status=task_status,
        )
        if step.status == WorkflowStep.Status.QUEUED and not step.celery_task_id:
            transaction.on_commit(
                lambda: _dispatch_intake_step(str(step.pk)),
                robust=True,
            )
    return True


@shared_task(name="agents.tasks.run_director_cycle")
def run_director_cycle() -> dict:
    """Create initial Project Manager tasks for projects that have no tasks yet."""
    claimed, reason = _claim_director_cycle()
    if not claimed:
        return {"skipped": True, "reason": reason}

    from projects.models import Project, ProjectTask  # noqa: PLC0415

    projects_without_tasks = (
        Project.objects.filter(status__in=ELIGIBLE_PROJECT_STATUSES)
        .annotate(
            has_tasks=Exists(ProjectTask.objects.filter(project_id=OuterRef("pk"))),
        )
        .filter(has_tasks=False)
        .order_by("created_at")
        .values_list("pk", flat=True)
    )

    created = 0
    skipped = 0
    errors = 0
    for project_id in projects_without_tasks.iterator():
        try:
            if _create_initial_project_task(project_id):
                created += 1
            else:
                skipped += 1
        except Exception:
            errors += 1
            logger.exception("Director could not process project %s", project_id)

    return {
        "skipped": False,
        "created": created,
        "projects_skipped": skipped,
        "errors": errors,
    }
