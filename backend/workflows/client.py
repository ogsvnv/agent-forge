"""Small producer-side contract for a DSH worker running outside Django."""

from typing import Any

from config.celery import app


def report_dsh_event(
    *,
    step_id: str,
    event_type: str,
    message: str = "",
    payload: dict[str, Any] | None = None,
    event_id: str | None = None,
) -> str:
    """Queue a DSH event for durable processing by the Django Celery worker."""
    result = app.send_task(
        "workflows.tasks.consume_dsh_event",
        kwargs={
            "step_id": str(step_id),
            "event_type": event_type,
            "message": message,
            "payload": payload or {},
            "external_id": event_id,
        },
        queue="default",
    )
    return result.id
