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


def enqueue_dsh_execution(  # noqa: PLR0913
    *,
    step_id: str,
    repository_url: str,
    base_branch: str,
    prompt: str,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    task_id: str | None = None,
    create_repository: bool = False,
    project_id: str = "",
    project_name: str = "",
    project_description: str = "",
) -> str:
    """Dispatch one workflow step to the isolated DSH worker queue."""
    result = app.send_task(
        "dsh_worker.tasks.execute_workflow_step",
        task_id=task_id,
        kwargs={
            "step_id": str(step_id),
            "repository_url": repository_url,
            "base_branch": base_branch,
            "prompt": prompt,
            "model": model,
            "provider": provider,
            "base_url": base_url,
            "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort,
            "create_repository": create_repository,
            "project_id": project_id,
            "project_name": project_name,
            "project_description": project_description,
        },
        queue="dsh",
    )
    return result.id
