"""Send DSH lifecycle events to the Django-owned event consumer."""

from typing import Any

from dsh_worker.celery import app


def report_event(
    *,
    step_id: str,
    event_type: str,
    message: str,
    event_id: str,
    payload: dict[str, Any] | None = None,
) -> None:
    """Publish an event for durable persistence by the Django Celery worker."""
    app.send_task(
        "workflows.tasks.consume_dsh_event",
        kwargs={
            "step_id": step_id,
            "event_type": event_type,
            "message": message,
            "payload": payload or {},
            "external_id": event_id,
        },
        queue="default",
    )
