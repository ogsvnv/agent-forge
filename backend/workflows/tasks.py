"""Celery tasks for workflow dispatch and DSH event persistence."""

from typing import Any

from celery import shared_task

from workflows.events import record_workflow_event
from workflows.models import WorkflowEvent


@shared_task(name="workflows.tasks.dispatch_project_workflows")
def dispatch_project_workflows() -> int:
    """Dispatch the next available employee steps for active project workflows."""
    from workflows.orchestration import dispatch_ready_project_steps  # noqa: PLC0415

    return dispatch_ready_project_steps()


@shared_task(name="workflows.tasks.consume_dsh_event")
def consume_dsh_event(
    step_id: str,
    event_type: str,
    message: str = "",
    payload: dict[str, Any] | None = None,
    external_id: str | None = None,
) -> str:
    """Persist a DSH callback sent through the private Celery broker."""
    event = record_workflow_event(
        step_id=step_id,
        source=WorkflowEvent.Source.DSH,
        event_type=event_type,
        message=message,
        payload=payload,
        external_id=external_id,
    )
    return str(event.pk)
