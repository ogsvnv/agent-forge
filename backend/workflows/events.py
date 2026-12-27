"""Apply workflow events and publish durable state changes to the office."""

import logging
from typing import Any
from uuid import UUID

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep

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
    statuses = list(run.steps.values_list("status", flat=True))
    if not statuses:
        status = WorkflowRun.Status.QUEUED
    elif WorkflowStep.Status.FAILED in statuses:
        status = WorkflowRun.Status.FAILED
    elif all(value == WorkflowStep.Status.SUCCEEDED for value in statuses):
        status = WorkflowRun.Status.SUCCEEDED
    elif all(value in TERMINAL_STEP_STATUSES for value in statuses):
        status = WorkflowRun.Status.CANCELLED
    elif any(
        value in (WorkflowStep.Status.REVIEW, WorkflowStep.Status.WAITING)
        for value in statuses
    ):
        status = WorkflowRun.Status.WAITING
    elif WorkflowStep.Status.RUNNING in statuses:
        status = WorkflowRun.Status.RUNNING
    else:
        status = WorkflowRun.Status.QUEUED

    if run.status != status:
        run.status = status
        run.save(update_fields=("status", "updated_at"))


def record_workflow_event(  # noqa: PLR0913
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
        step = WorkflowStep.objects.select_for_update().select_related("agent").get(pk=step_id)

        if external_id:
            existing = WorkflowEvent.objects.filter(source=source, external_id=external_id).first()
            if existing:
                return existing

        text = message or str(
            event_payload.get("message") or EVENT_MESSAGES.get(event_type, event_type)
        )
        event = WorkflowEvent.objects.create(
            step=step,
            source=source,
            event_type=event_type,
            message=text,
            payload=event_payload,
            external_id=external_id,
        )

        update_fields = set()
        target_status = EVENT_STATUS.get(event_type)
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
            step.last_message = message or str(event_payload["message"])
            update_fields.add("last_message")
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

        event_data = {
            "id": str(event.pk),
            "agent": step.agent.name,
            "message": event.message,
            "created_at": event.created_at.isoformat(),
        }
        transaction.on_commit(lambda: _broadcast_office_change(event_data))

    return event
