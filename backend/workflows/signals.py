"""Translate tracked Celery task lifecycle signals into workflow events."""

import logging

from celery.signals import task_failure, task_postrun, task_prerun

from workflows.events import record_workflow_event
from workflows.models import WorkflowEvent, WorkflowStep

logger = logging.getLogger(__name__)


def _record_signal_event(
    *,
    kwargs: dict,
    task_id: str,
    task_name: str,
    event_type: str,
    message: str,
) -> None:
    step_id = kwargs.get("workflow_step_id")
    if not step_id:
        return

    try:
        record_workflow_event(
            step_id=str(step_id),
            source=WorkflowEvent.Source.CELERY,
            event_type=event_type,
            message=message,
            payload={"task_id": task_id, "task_name": task_name},
            external_id=f"{task_id}:{event_type}",
        )
    except (TypeError, ValueError, WorkflowStep.DoesNotExist):
        logger.exception("Unable to record Celery event for workflow step %s", step_id)


@task_prerun.connect(dispatch_uid="workflows.task_prerun", weak=False)
def on_task_prerun(sender, task_id, task, args, kwargs, **signal_kwargs):
    """Mark a step as running when its tracked Celery task starts."""
    _record_signal_event(
        kwargs=kwargs or {},
        task_id=task_id,
        task_name=getattr(sender, "name", str(sender)),
        event_type="task.started",
        message="Celery начал выполнение этапа.",
    )


@task_postrun.connect(dispatch_uid="workflows.task_postrun", weak=False)
def on_task_postrun(sender, task_id, task, args, kwargs, retval, state, **signal_kwargs):
    """Mark a tracked step as successful after its Celery task completes."""
    if state != "SUCCESS":
        return
    _record_signal_event(
        kwargs=kwargs or {},
        task_id=task_id,
        task_name=getattr(sender, "name", str(sender)),
        event_type="task.succeeded",
        message="Celery завершил задачу.",
    )


@task_failure.connect(dispatch_uid="workflows.task_failure", weak=False)
def on_task_failure(sender, task_id, exception, args, kwargs, einfo, **signal_kwargs):
    """Mark a tracked step as failed after its Celery task raises."""
    _record_signal_event(
        kwargs=kwargs or {},
        task_id=task_id,
        task_name=getattr(sender, "name", str(sender)),
        event_type="task.failed",
        message=str(exception),
    )
