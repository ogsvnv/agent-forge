"""Apply workflow events and publish durable state changes to the office."""

import json
import logging
import re
from typing import Any
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from projects.models import Project, ProjectTask

from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep, WorkflowTask
from workflows.pipeline import PROJECT_PIPELINE_KEYS

logger = logging.getLogger(__name__)


class WorkerLeaseLost(Exception):
    """Raised when an event comes from a worker that no longer owns the step."""

    def __init__(self, message: str, code: str = "lease_lost"):
        super().__init__(message)
        self.code = code


ACTIVE_STEP_STATUSES = (
    WorkflowStep.Status.QUEUED,
    WorkflowStep.Status.RUNNING,
    WorkflowStep.Status.REVIEW,
    WorkflowStep.Status.WAITING,
)

TERMINAL_STEP_STATUSES = (
    WorkflowStep.Status.SUCCEEDED,
    WorkflowStep.Status.FAILED,
    WorkflowStep.Status.CANCELLED,
)

EVENT_STATUS = {
    "task.started": WorkflowStep.Status.RUNNING,
    "dsh.started": WorkflowStep.Status.RUNNING,
    "dsh.progress": WorkflowStep.Status.RUNNING,
    "dsh.message": WorkflowStep.Status.RUNNING,
    "review.started": WorkflowStep.Status.REVIEW,
    "approval.required": WorkflowStep.Status.WAITING,
    "step.waiting": WorkflowStep.Status.WAITING,
    "task.succeeded": WorkflowStep.Status.SUCCEEDED,
    "dsh.completed": WorkflowStep.Status.SUCCEEDED,
    "step.succeeded": WorkflowStep.Status.SUCCEEDED,
    "task.failed": WorkflowStep.Status.FAILED,
    "dsh.failed": WorkflowStep.Status.FAILED,
    "step.failed": WorkflowStep.Status.FAILED,
    "step.cancelled": WorkflowStep.Status.CANCELLED,
}

EVENT_MESSAGES = {
    "step.assigned": "Сотрудник получил новую задачу.",
    "repository.created": "Project Manager создал приватный GitHub-репозиторий и README.md.",
    "task.started": "Celery начал выполнение этапа.",
    "dsh.started": "DSH начал работу.",
    "dsh.progress": "DSH сообщил о ходе выполнения.",
    "dsh.message": "DSH отправил сообщение.",
    "review.started": "Начата проверка результата.",
    "approval.required": "Требуется подтверждение.",
    "step.waiting": "Этап ожидает продолжения.",
    "task.succeeded": "Celery завершил задачу.",
    "dsh.completed": "DSH завершил работу.",
    "step.succeeded": "Этап завершён.",
    "task.failed": "Celery завершил задачу с ошибкой.",
    "dsh.failed": "DSH сообщил об ошибке.",
    "step.failed": "Этап завершился с ошибкой.",
    "step.cancelled": "Этап отменён.",
}


def _broadcast_office_change(event_data: dict[str, Any]) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            "office",
            {"type": "office.changed", "event": event_data},
        )
    except Exception:
        logger.exception("Unable to broadcast workflow event to the office")


def _update_run_status(run: WorkflowRun) -> None:
    steps = list(run.steps.values_list("key", "status"))
    statuses = [status for _, status in steps]
    if not statuses:
        status = WorkflowRun.Status.QUEUED
    elif WorkflowStep.Status.FAILED in statuses:
        status = WorkflowRun.Status.FAILED
    elif all(value == WorkflowStep.Status.CANCELLED for value in statuses):
        status = WorkflowRun.Status.CANCELLED
    elif any(
        value in (WorkflowStep.Status.REVIEW, WorkflowStep.Status.WAITING) for value in statuses
    ):
        status = WorkflowRun.Status.WAITING
    elif run.project_id:
        successful_keys = {key for key, value in steps if value == WorkflowStep.Status.SUCCEEDED}
        status = (
            WorkflowRun.Status.SUCCEEDED
            if PROJECT_PIPELINE_KEYS.issubset(successful_keys)
            else WorkflowRun.Status.RUNNING
        )
    elif all(value == WorkflowStep.Status.SUCCEEDED for value in statuses):
        status = WorkflowRun.Status.SUCCEEDED
    elif WorkflowStep.Status.RUNNING in statuses:
        status = WorkflowRun.Status.RUNNING
    else:
        status = WorkflowRun.Status.QUEUED

    if run.status != status:
        run.status = status
        run.save(update_fields=("status", "updated_at"))


def _schedule_project_dispatch() -> None:
    """Wake the dispatcher after a project step reaches a terminal state."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    try:
        dispatch_project_workflows.delay()
    except Exception:
        logger.exception("Unable to schedule the next project workflow step")


def _sync_project_task_status(step: WorkflowStep) -> None:
    """Project the workflow state onto its linked company-wide task."""
    if step.task_id is None:
        return

    status_map = {
        WorkflowStep.Status.RUNNING: ProjectTask.Status.IN_PROGRESS,
        WorkflowStep.Status.REVIEW: ProjectTask.Status.IN_PROGRESS,
        WorkflowStep.Status.WAITING: ProjectTask.Status.BLOCKED,
        WorkflowStep.Status.SUCCEEDED: ProjectTask.Status.COMPLETED,
        WorkflowStep.Status.FAILED: ProjectTask.Status.BLOCKED,
        WorkflowStep.Status.CANCELLED: ProjectTask.Status.BLOCKED,
    }
    task_status = status_map.get(step.status)
    if task_status:
        ProjectTask.objects.filter(pk=step.task_id).exclude(status=task_status).update(
            status=task_status,
            updated_at=timezone.now(),
        )


def _extract_agent_result(result: str) -> dict[str, Any]:
    """Extract optional machine-readable metadata returned by a DSH employee."""
    match = re.search(
        r"<!-- AGENT_FORGE_RESULT: *({.*?}) *-->",
        result,
        flags=re.DOTALL,
    )
    if match is None:
        return {}
    try:
        metadata = json.loads(match.group(1))
    except json.JSONDecodeError:
        return {}
    return metadata if isinstance(metadata, dict) else {}


def record_workflow_event(  # noqa: PLR0912, PLR0913, PLR0915
    *,
    step_id: UUID | str,
    source: str,
    event_type: str,
    message: str = "",
    payload: dict[str, Any] | None = None,
    external_id: str | None = None,
    expected_worker_id: str | None = None,
    allow_worker_takeover: bool = False,
) -> WorkflowEvent:
    """Persist an event, update its step, and notify connected office clients."""
    event_payload = dict(payload or {})
    with transaction.atomic():
        step_query = WorkflowStep.objects.select_for_update(
            of=("self", "agent", "run")
        ).select_related("agent", "run", "task")
        step = step_query.get(pk=step_id)

        if external_id:
            existing = WorkflowEvent.objects.filter(source=source, external_id=external_id).first()
            if existing:
                return existing

        if expected_worker_id:
            if allow_worker_takeover:
                if step.status in TERMINAL_STEP_STATUSES:
                    raise WorkerLeaseLost("Этап уже завершён.", code="step_terminal")
                step.worker_id = expected_worker_id
            elif step.worker_id != expected_worker_id:
                raise WorkerLeaseLost("Worker больше не владеет этим этапом.")

        text = message or str(
            event_payload.get("message") or EVENT_MESSAGES.get(event_type, event_type)
        )
        target_status = EVENT_STATUS.get(event_type)
        result_text = event_payload.get("result")
        stored_event_type = event_type
        if source == WorkflowEvent.Source.DSH and event_type == "dsh.completed":
            metadata = _extract_agent_result(result_text if isinstance(result_text, str) else "")
            if metadata:
                event_payload["agent_result"] = metadata
                for field in ("branch", "commit_sha"):
                    value = metadata.get(field)
                    if isinstance(value, str) and value:
                        event_payload[field] = value

                project_id = step.run.project_id
                if project_id is None and step.task_id:
                    project_id = step.task.project_id
                repository_url = metadata.get("repository_url")
                default_branch = metadata.get("default_branch")
                if (
                    project_id
                    and isinstance(repository_url, str)
                    and isinstance(default_branch, str)
                ):
                    from workflows.orchestration import (  # noqa: PLC0415
                        normalize_github_repository_url,
                        validate_base_branch,
                    )

                    normalized_repository_url = normalize_github_repository_url(repository_url)
                    validate_base_branch(default_branch)
                    project = Project.objects.select_for_update().get(pk=project_id)
                    update_fields = []
                    repository_matches = not project.repository_url
                    if project.repository_url:
                        repository_matches = (
                            normalize_github_repository_url(project.repository_url)
                            == normalized_repository_url
                        )
                    else:
                        project.repository_url = repository_url
                        update_fields.append("repository_url")
                    if repository_matches and project.default_branch != default_branch:
                        project.default_branch = default_branch
                        update_fields.append("default_branch")
                    if update_fields:
                        project.save(update_fields=(*update_fields, "updated_at"))

        event = WorkflowEvent.objects.create(
            step=step,
            source=source,
            event_type=stored_event_type,
            message=text,
            payload=event_payload,
            external_id=external_id,
        )

        update_fields = set()
        if expected_worker_id:
            if target_status in TERMINAL_STEP_STATUSES:
                step.worker_id = ""
                update_fields.add("worker_id")
            else:
                step.heartbeat_at = timezone.now()
                update_fields.add("heartbeat_at")
                if allow_worker_takeover:
                    update_fields.add("worker_id")
        if target_status and step.status not in TERMINAL_STEP_STATUSES:
            step.status = target_status
            update_fields.add("status")
            if (
                target_status in (WorkflowStep.Status.RUNNING, WorkflowStep.Status.REVIEW)
                and step.started_at is None
            ):
                step.started_at = timezone.now()
                update_fields.add("started_at")
            if target_status in TERMINAL_STEP_STATUSES:
                step.finished_at = timezone.now()
                update_fields.add("finished_at")

        if message or event_payload.get("message"):
            step.last_message = text
            update_fields.add("last_message")
        if event_type == "dsh.completed" and isinstance(result_text, str):
            step.result = result_text[:20000]
            update_fields.add("result")
        if source == WorkflowEvent.Source.CELERY and event_payload.get("task_id"):
            step.celery_task_id = str(event_payload["task_id"])
            update_fields.add("celery_task_id")
        if source == WorkflowEvent.Source.DSH and event_payload.get("session_id"):
            step.dsh_session_id = str(event_payload["session_id"])
            update_fields.add("dsh_session_id")

        if update_fields:
            update_fields.add("updated_at")
            step.save(update_fields=tuple(update_fields))

        run = WorkflowRun.objects.select_for_update().get(pk=step.run_id)
        _update_run_status(run)
        _sync_project_task_status(step)
        if run.project_id:
            if step.status == WorkflowStep.Status.FAILED:
                Project.objects.filter(pk=run.project_id).update(
                    status=Project.Status.ON_HOLD,
                    updated_at=timezone.now(),
                )
            elif run.status == WorkflowRun.Status.SUCCEEDED:
                Project.objects.filter(pk=run.project_id).update(
                    status=Project.Status.COMPLETED,
                    updated_at=timezone.now(),
                )
            elif step.status == WorkflowStep.Status.RUNNING:
                Project.objects.filter(pk=run.project_id).update(
                    status=Project.Status.ACTIVE,
                    updated_at=timezone.now(),
                )

        event_data = {
            "id": str(event.pk),
            "agent": step.agent.name,
            "message": event.message,
            "created_at": event.created_at.isoformat(),
        }
        transaction.on_commit(lambda: _broadcast_office_change(event_data))
        if run.project_id and step.status in TERMINAL_STEP_STATUSES:
            transaction.on_commit(_schedule_project_dispatch)

    return event


def _update_task_run_status(run: WorkflowRun) -> None:
    """Aggregate a run's status from its workflow tasks."""
    statuses = list(run.tasks.values_list("status", flat=True))
    if not statuses:
        status = WorkflowRun.Status.QUEUED
    elif WorkflowTask.Status.FAILED in statuses:
        status = WorkflowRun.Status.FAILED
    elif all(value == WorkflowTask.Status.CANCELLED for value in statuses):
        status = WorkflowRun.Status.CANCELLED
    elif any(
        value in (WorkflowTask.Status.REVIEW, WorkflowTask.Status.WAITING) for value in statuses
    ):
        status = WorkflowRun.Status.WAITING
    elif all(value == WorkflowTask.Status.SUCCEEDED for value in statuses):
        status = WorkflowRun.Status.SUCCEEDED
    elif WorkflowTask.Status.RUNNING in statuses:
        status = WorkflowRun.Status.RUNNING
    else:
        status = WorkflowRun.Status.QUEUED

    if run.status != status:
        run.status = status
        run.save(update_fields=("status", "updated_at"))


def record_workflow_task_event(  # noqa: PLR0912, PLR0913, PLR0915
    *,
    task_id: UUID | str,
    source: str,
    event_type: str,
    message: str = "",
    payload: dict[str, Any] | None = None,
    external_id: str | None = None,
    expected_worker_id: str | None = None,
    allow_worker_takeover: bool = False,
) -> WorkflowEvent:
    """Persist an event, update its workflow task, and notify office clients."""
    event_payload = dict(payload or {})
    with transaction.atomic():
        task = (
            WorkflowTask.objects.select_for_update(of=("self", "agent", "run"))
            .select_related("agent", "run", "project")
            .get(pk=task_id)
        )

        if external_id:
            existing = WorkflowEvent.objects.filter(source=source, external_id=external_id).first()
            if existing:
                return existing

        if expected_worker_id:
            if allow_worker_takeover:
                if task.status in TERMINAL_STEP_STATUSES:
                    raise WorkerLeaseLost("Задача уже завершена.", code="step_terminal")
                task.worker_id = expected_worker_id
            elif task.worker_id != expected_worker_id:
                raise WorkerLeaseLost("Worker больше не владеет этой задачей.")

        text = message or str(
            event_payload.get("message") or EVENT_MESSAGES.get(event_type, event_type)
        )
        target_status = EVENT_STATUS.get(event_type)
        result_text = event_payload.get("result")

        event = WorkflowEvent.objects.create(
            task=task,
            source=source,
            event_type=event_type,
            message=text,
            payload=event_payload,
            external_id=external_id,
        )

        update_fields = set()
        if expected_worker_id:
            if target_status in TERMINAL_STEP_STATUSES:
                task.worker_id = ""
                update_fields.add("worker_id")
            else:
                task.heartbeat_at = timezone.now()
                update_fields.add("heartbeat_at")
                if allow_worker_takeover:
                    update_fields.add("worker_id")
        if target_status and task.status not in TERMINAL_STEP_STATUSES:
            task.status = target_status
            update_fields.add("status")
            if (
                target_status in (WorkflowTask.Status.RUNNING, WorkflowTask.Status.REVIEW)
                and task.started_at is None
            ):
                task.started_at = timezone.now()
                update_fields.add("started_at")
            if target_status in TERMINAL_STEP_STATUSES:
                task.finished_at = timezone.now()
                update_fields.add("finished_at")

        if message or event_payload.get("message"):
            task.last_message = text
            update_fields.add("last_message")
        if event_type == "dsh.completed" and isinstance(result_text, str):
            task.result = result_text[:20000]
            update_fields.add("result")
        if source == WorkflowEvent.Source.CELERY and event_payload.get("task_id"):
            task.celery_task_id = str(event_payload["task_id"])
            update_fields.add("celery_task_id")
        if source == WorkflowEvent.Source.DSH and event_payload.get("session_id"):
            task.dsh_session_id = str(event_payload["session_id"])
            update_fields.add("dsh_session_id")

        if update_fields:
            update_fields.add("updated_at")
            task.save(update_fields=tuple(update_fields))

        if task.run_id:
            run = WorkflowRun.objects.select_for_update().get(pk=task.run_id)
            _update_task_run_status(run)
        if task.project_id:
            if task.status == WorkflowTask.Status.FAILED:
                Project.objects.filter(pk=task.project_id).update(
                    status=Project.Status.ON_HOLD,
                    updated_at=timezone.now(),
                )
            elif task.status == WorkflowTask.Status.RUNNING:
                Project.objects.filter(pk=task.project_id).update(
                    status=Project.Status.ACTIVE,
                    updated_at=timezone.now(),
                )
            elif (
                task.status == WorkflowTask.Status.SUCCEEDED
                and not WorkflowTask.objects.filter(
                    project_id=task.project_id,
                    status__in=(
                        WorkflowTask.Status.QUEUED,
                        WorkflowTask.Status.RUNNING,
                        WorkflowTask.Status.REVIEW,
                        WorkflowTask.Status.WAITING,
                    ),
                ).exists()
            ):
                Project.objects.filter(pk=task.project_id).update(
                    status=Project.Status.COMPLETED,
                    updated_at=timezone.now(),
                )

        event_data = {
            "id": str(event.pk),
            "agent": task.agent.name if task.agent_id else "",
            "message": event.message,
            "created_at": event.created_at.isoformat(),
        }
        transaction.on_commit(lambda: _broadcast_office_change(event_data))
        if task.status in TERMINAL_STEP_STATUSES:
            transaction.on_commit(_schedule_project_dispatch)

    return event
