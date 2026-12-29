"""Authenticated JSON client for the private Agent Forge worker API."""

import json
import os
import time
from http import HTTPStatus
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MAX_REQUEST_ATTEMPTS = 3


class WorkerApiError(RuntimeError):
    """Raised when the Django worker API rejects a request or is unavailable."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        code: str | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class WorkerApiClient:
    """Send worker lifecycle messages to Django over the private Docker network."""

    def __init__(self):
        base_url = os.getenv("DSH_WORKER_API_URL", "").strip()
        self.base_url = base_url.rstrip("/") + "/"
        self.token = os.getenv("DSH_WORKER_API_TOKEN", "")
        self.timeout = float(os.getenv("DSH_WORKER_API_TIMEOUT_SECONDS", "10"))
        if not base_url:
            raise RuntimeError("DSH_WORKER_API_URL must be configured")
        if not self.token:
            raise RuntimeError("DSH_WORKER_API_TOKEN must be configured")
        if self.timeout <= 0:
            raise RuntimeError("DSH_WORKER_API_TIMEOUT_SECONDS must be positive")

    def _post(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(
            self.base_url + path.lstrip("/"),
            data=body,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        last_error = None
        for attempt in range(MAX_REQUEST_ATTEMPTS):
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    response_body = response.read()
                if not response_body:
                    return {}
                result = json.loads(response_body)
                if not isinstance(result, dict):
                    raise WorkerApiError("Worker API вернул некорректный JSON-объект.")
                return result
            except HTTPError as exc:
                try:
                    error_payload = json.loads(exc.read())
                except (json.JSONDecodeError, UnicodeDecodeError):
                    error_payload = {}
                if isinstance(error_payload, dict):
                    details = error_payload.get("detail", "Worker API request failed.")
                    error_code = error_payload.get("code")
                else:
                    details = "Worker API request failed."
                    error_code = None
                error = WorkerApiError(str(details), status_code=exc.code, code=error_code)
                if (
                    exc.code < HTTPStatus.INTERNAL_SERVER_ERROR
                    or attempt == MAX_REQUEST_ATTEMPTS - 1
                ):
                    raise error from exc
                last_error = error
            except (URLError, TimeoutError, OSError) as exc:
                last_error = WorkerApiError(f"Worker API недоступен: {type(exc).__name__}")
                if attempt == MAX_REQUEST_ATTEMPTS - 1:
                    raise last_error from exc
            if attempt < MAX_REQUEST_ATTEMPTS - 1:
                time.sleep(2**attempt)
        raise last_error or WorkerApiError("Worker API request failed.")

    def send_event(  # noqa: PLR0913
        self,
        *,
        step_id: str,
        worker_id: str,
        event_type: str,
        message: str,
        event_id: str,
        payload: dict | None = None,
        kind: str = "step",
    ) -> dict:
        segment = "tasks" if kind == "task" else "steps"
        return self._post(
            f"{segment}/{step_id}/events/",
            {
                "schema_version": "1.0",
                "worker_id": worker_id,
                "event_type": event_type,
                "message": message,
                "event_id": event_id,
                "payload": payload or {},
            },
        )

    def store_prompt(  # noqa: PLR0913
        self,
        *,
        step_id: str,
        worker_id: str,
        session_id: str,
        attempt_id: str,
        prompt_type: str,
        prompt: str,
    ) -> dict:
        """Persist the exact prompt before it is sent to the DSH SDK."""
        return self._post(
            f"steps/{step_id}/prompts/",
            {
                "schema_version": "1.0",
                "worker_id": worker_id,
                "session_id": session_id,
                "attempt_id": attempt_id,
                "prompt_type": prompt_type,
                "prompt": prompt,
            },
        )

    def heartbeat(self, *, step_id: str, worker_id: str, kind: str = "step") -> dict:
        segment = "tasks" if kind == "task" else "steps"
        return self._post(
            f"{segment}/{step_id}/heartbeat/",
            {"schema_version": "1.0", "worker_id": worker_id},
        )

    def github_credentials(self, project_id: str) -> dict:
        """Fetch the project's GitHub credentials for one execution."""
        response = self._post(
            f"projects/{project_id}/github-credentials/",
            {"schema_version": "1.0"},
        )
        private_key = response.get("github_ssh_private_key", "")
        token = response.get("github_token", "")
        if not isinstance(private_key, str) or not isinstance(token, str):
            raise WorkerApiError("Worker API вернул некорректные учётные данные GitHub.")
        return {"github_ssh_private_key": private_key, "github_token": token}

    def cleanup_candidates(self) -> tuple[list[str], list[str]]:
        """Fetch step and task IDs explicitly approved for cleanup by Django."""
        response = self._post("cleanup/candidates/", {"schema_version": "1.0"})
        step_ids = response.get("step_ids")
        task_ids = response.get("task_ids", [])
        if (
            not isinstance(step_ids, list)
            or not all(isinstance(step_id, str) for step_id in step_ids)
            or not isinstance(task_ids, list)
            or not all(isinstance(task_id, str) for task_id in task_ids)
        ):
            raise WorkerApiError("Worker API вернул некорректный список очистки.")
        return step_ids, task_ids

    def acknowledge_workspace_cleanup(
        self, step_ids: list[str], task_ids: list[str] | None = None
    ) -> int:
        """Acknowledge filesystem cleanup for a batch of terminal executions."""
        response = self._post(
            "cleanup/complete/",
            {
                "schema_version": "1.0",
                "step_ids": step_ids,
                "task_ids": task_ids or [],
            },
        )
        updated = response.get("updated")
        updated_tasks = response.get("updated_tasks", 0)
        if (
            isinstance(updated, bool)
            or not isinstance(updated, int)
            or updated < 0
            or isinstance(updated_tasks, bool)
            or not isinstance(updated_tasks, int)
            or updated_tasks < 0
        ):
            raise WorkerApiError("Worker API вернул некорректное число подтверждений.")
        return updated + updated_tasks
