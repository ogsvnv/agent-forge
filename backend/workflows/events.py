"""Apply workflow events and publish durable state changes to the office."""

import logging
from typing import Any
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from projects.models import Project, ProjectStage

from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep
from workflows.pipeline import PROJECT_PIPELINE_BY_KEY, PROJECT_PIPELINE_KEYS

logger = logging.getLogger(__name__)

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


def _sync_project_stages(step: WorkflowStep, target_status: str, message: str) -> None:
    """Reflect a workflow employee step on its corresponding project stages."""
    spec = PROJECT_PIPELINE_BY_KEY.get(step.key)
    if step.run.project_id is None or spec is None:
        return

    now = timezone.now()
    stages = ProjectStage.objects.select_for_update().filter(
        project_id=step.run.project_id,
        number__in=spec.stage_numbers,
    )
    for stage in stages:
        if target_status == WorkflowStep.Status.RUNNING:
            if stage.status != ProjectStage.Status.COMPLETED:
                stage.status = ProjectStage.Status.IN_PROGRESS
                if stage.started_at is None:
                    stage.started_at = now
        elif target_status == WorkflowStep.Status.SUCCEEDED:
            if stage.number in spec.completed_stage_numbers:
                stage.status = ProjectStage.Status.COMPLETED
                stage.finished_at = now
        elif target_status == WorkflowStep.Status.FAILED:
            stage.status = ProjectStage.Status.BLOCKED
        else:
            continue
        stage.last_message = message[:2000]
        stage.save(
            update_fields=(
                "status",
                "started_at",
                "finished_at",
                "last_message",
                "updated_at",
            )
        )


def _quality_gate(step: WorkflowStep, result: str) -> str | None:
    """Require explicit approval from code review and QA before continuing."""
    first_line = next((line.strip() for line in result.splitlines() if line.strip()), "")
    if step.key == "review" and first_line != "REVIEW_RESULT: APPROVED":
        return "Ревью не подтвердило готовность изменений. Workflow остановлен."
    if step.key == "testing" and first_line != "TEST_RESULT: PASSED":
        return "QA не подтвердил успешное прохождение проверок. Workflow остановлен."
    return None


def record_workflow_event(  # noqa: PLR0912, PLR0913, PLR0915
    *,
    step_id: UUID | str,
    source: str,
    event_type: str,
    message: str = "",
    payload: dict[str, Any] | None = None,
    external_id: str | None = None,
) -> WorkflowEvent:
    """Persist an event, update its step, and notify connected office clients."""
    event_payload = payload or {}
    with transaction.atomic():
        step_query = WorkflowStep.objects.select_for_update().select_related("agent", "run")
        step = step_query.get(pk=step_id)

        if external_id:
            existing = WorkflowEvent.objects.filter(source=source, external_id=external_id).first()
            if existing:
                return existing

        text = message or str(
            event_payload.get("message") or EVENT_MESSAGES.get(event_type, event_type)
        )
        target_status = EVENT_STATUS.get(event_type)
        result_text = event_payload.get("result")
        gate_error = None
        if (
            source == WorkflowEvent.Source.DSH
            and event_type == "dsh.completed"
            and step.key in {"review", "testing"}
        ):
            gate_result = result_text if isinstance(result_text, str) else ""
            gate_error = _quality_gate(step, gate_result)
            if gate_error:
                target_status = WorkflowStep.Status.FAILED
                text = f"{text}\n\n{gate_error}"[:2000]
        stored_event_type = "step.failed" if gate_error else event_type

        if (
            source == WorkflowEvent.Source.DSH
            and event_type == "repository.created"
            and step.key == "intake"
            and step.run.project_id
        ):
            repository_url = event_payload.get("repository_url")
            default_branch = event_payload.get("default_branch")
            if isinstance(repository_url, str) and isinstance(default_branch, str):
                from workflows.orchestration import (  # noqa: PLC0415
                    normalize_github_repository_url,
                    validate_base_branch,
                )

                normalize_github_repository_url(repository_url)
                validate_base_branch(default_branch)
                project = Project.objects.select_for_update().get(pk=step.run.project_id)
                if not project.repository_url:
                    project.repository_url = repository_url
                    project.default_branch = default_branch
                    project.save(update_fields=("repository_url", "default_branch", "updated_at"))

        event = WorkflowEvent.objects.create(
            step=step,
            source=source,
            event_type=stored_event_type,
            message=text,
            payload=event_payload,
            external_id=external_id,
        )

        update_fields = set()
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

        if message or event_payload.get("message") or gate_error:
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
        if run.project_id:
            _sync_project_stages(step, step.status, text)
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
