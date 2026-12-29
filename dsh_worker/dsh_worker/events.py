"""Send DSH lifecycle events to the Django-owned internal API."""

from functools import lru_cache
from typing import Any

from dsh_worker.api import WorkerApiClient


@lru_cache(maxsize=1)
def _client() -> WorkerApiClient:
    return WorkerApiClient()


def report_event(  # noqa: PLR0913
    *,
    step_id: str,
    worker_id: str,
    event_type: str,
    message: str,
    event_id: str,
    payload: dict[str, Any] | None = None,
    kind: str = "step",
) -> None:
    """Persist a lifecycle event through Django's authenticated JSON API."""
    _client().send_event(
        step_id=step_id,
        worker_id=worker_id,
        event_type=event_type,
        message=message,
        event_id=event_id,
        payload=payload,
        kind=kind,
    )


def report_heartbeat(*, step_id: str, worker_id: str, kind: str = "step") -> None:
    """Refresh the current worker heartbeat without adding a chat event."""
    _client().heartbeat(step_id=step_id, worker_id=worker_id, kind=kind)
