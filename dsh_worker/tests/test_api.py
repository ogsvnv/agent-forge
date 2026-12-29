"""Tests for the authenticated DSH Worker HTTP client."""

import json
from http import HTTPStatus
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

import pytest
from dsh_worker.api import WorkerApiClient, WorkerApiError


def make_client(monkeypatch):
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")
    return WorkerApiClient()


def test_worker_api_client_requires_url_and_token(monkeypatch):
    monkeypatch.delenv("DSH_WORKER_API_URL", raising=False)
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")
    with pytest.raises(RuntimeError, match="DSH_WORKER_API_URL"):
        WorkerApiClient()

    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend/")
    monkeypatch.delenv("DSH_WORKER_API_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="DSH_WORKER_API_TOKEN"):
        WorkerApiClient()


def test_send_event_uses_versioned_json_and_bearer_auth(monkeypatch):
    client = make_client(monkeypatch)
    response = BytesIO(b'{"schema_version":"1.0","event_id":"event-1"}')
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return response.read()

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["auth"] = request.get_header("Authorization")
        captured["content_type"] = request.get_header("Content-type")
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        return FakeResponse()

    with patch("dsh_worker.api.urlopen", side_effect=fake_urlopen):
        result = client.send_event(
            step_id="step-1",
            worker_id="worker-1",
            event_type="dsh.progress",
            message="working",
            event_id="event-1",
            payload={"progress": 10},
        )

    assert result["event_id"] == "event-1"
    assert captured["url"].endswith("/steps/step-1/events/")
    assert captured["auth"] == "Bearer test-token"
    assert captured["content_type"] == "application/json"
    assert captured["body"]["schema_version"] == "1.0"
    assert captured["body"]["worker_id"] == "worker-1"
    assert captured["body"]["payload"] == {"progress": 10}


def test_github_credentials_posts_to_project_endpoint(monkeypatch):
    client = make_client(monkeypatch)
    response = BytesIO(
        b'{"schema_version":"1.0","github_ssh_private_key":"KEY","github_token":"TOKEN"}'
    )
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return response.read()

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = json.loads(request.data)
        return FakeResponse()

    with patch("dsh_worker.api.urlopen", side_effect=fake_urlopen):
        result = client.github_credentials("project-1")

    assert result == {"github_ssh_private_key": "KEY", "github_token": "TOKEN"}
    assert captured["url"].endswith("/projects/project-1/github-credentials/")
    assert captured["body"]["schema_version"] == "1.0"


def test_worker_api_client_does_not_retry_client_errors(monkeypatch):
    client = make_client(monkeypatch)
    error = HTTPError(
        "http://backend/",
        409,
        "Conflict",
        {},
        BytesIO(b'{"detail":"lease lost","code":"lease_lost"}'),
    )
    with (
        patch("dsh_worker.api.urlopen", side_effect=error) as urlopen,
        pytest.raises(WorkerApiError, match="lease lost") as raised,
    ):
        client.heartbeat(step_id="step-1", worker_id="worker-1")

    assert raised.value.status_code == HTTPStatus.CONFLICT
    assert raised.value.code == "lease_lost"
    urlopen.assert_called_once()
