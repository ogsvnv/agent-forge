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


def enqueue_dsh_task_execution(  # noqa: PLR0913
    *,
    task_id: str,
    prompt: str,
    project_id: str | None = None,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    celery_task_id: str | None = None,
) -> str:
    """Dispatch one workflow task to the isolated DSH runtime."""
    result = app.send_task(
        "dsh_worker.tasks.execute_workflow_task",
        task_id=celery_task_id,
        kwargs={
            "task_id": str(task_id),
            "prompt": prompt,
            "project_id": str(project_id) if project_id else None,
            "model": model,
            "provider": provider,
            "base_url": base_url,
            "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort,
        },
        queue="dsh",
    )
    return result.id


def enqueue_dsh_execution(  # noqa: PLR0913
    *,
    step_id: str,
    prompt: str,
    project_id: str | None = None,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    task_id: str | None = None,
) -> str:
    """Dispatch one employee request to the isolated DSH runtime."""
    result = app.send_task(
        "dsh_worker.tasks.execute_workflow_step",
        task_id=task_id,
        kwargs={
            "step_id": str(step_id),
            "prompt": prompt,
            "project_id": str(project_id) if project_id else None,
            "model": model,
            "provider": provider,
            "base_url": base_url,
            "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort,
        },
        queue="dsh",
    )
    return result.id
