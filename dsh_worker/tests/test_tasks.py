import fcntl
import json
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from dsh_worker import tasks

TIME_LIMIT_GRACE_SECONDS = 60
OPENAI_COMPAT_MAX_TOKENS = 4096


def test_execution_state_is_written_atomically_and_read_back(tmp_path):
    state_file = tmp_path / "execution.json"
    expected = {
        "status": "completed",
        "session_id": "workflow-step-1",
        "final_response": "Отчёт сотрудника сохранён.",
    }

    tasks._write_state(state_file, expected)

    assert tasks._read_state(state_file) == expected
    assert json.loads(state_file.read_text(encoding="utf-8")) == expected
    assert list(tmp_path.iterdir()) == [state_file]


def test_missing_execution_state_is_new(tmp_path):
    assert tasks._read_state(tmp_path / "execution.json") == {"status": "new"}


@pytest.mark.parametrize("content", ["{broken", "[]", '{"status":"unknown"}'])
def test_invalid_execution_state_fails_closed(tmp_path, content):
    state_file = tmp_path / "execution.json"
    state_file.write_text(content, encoding="utf-8")

    with pytest.raises(RuntimeError):
        tasks._read_state(state_file)


def test_saved_dsh_data_is_detected_without_removing_it(tmp_path):
    dsh_home = tmp_path / "dsh-home"
    dsh_home.mkdir()
    assert not tasks._has_saved_data(dsh_home)

    session_file = dsh_home / "session.jsonl"
    session_file.write_text("session", encoding="utf-8")

    assert tasks._has_saved_data(dsh_home)
    assert session_file.read_text(encoding="utf-8") == "session"


def test_dsh_uses_workspace_and_inherits_github_credentials(tmp_path, monkeypatch):
    harness_options = {}
    inherited_credentials = {}

    class FakeHarness:
        def __init__(self, **kwargs):
            harness_options.update(kwargs)
            inherited_credentials["token"] = tasks.os.environ.get("GITHUB_TOKEN")
            inherited_credentials["ssh_auth_sock"] = tasks.os.environ.get("SSH_AUTH_SOCK")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id, on_notification=None):
            assert prompt == "Create the project repository."
            return SimpleNamespace(finish_reason="completed", final_response="done")

    workspace = tmp_path / "workspace"
    dsh_home = tmp_path / "dsh-home"
    monkeypatch.delenv("DSH_PROFILE", raising=False)
    monkeypatch.delenv("DSH_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "dsh-github-token")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/ssh-agent.sock")
    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    result = tasks._run_dsh(
        dsh_home=dsh_home,
        workspace=workspace,
        session_id="workflow-step-1",
        prompt="Create the project repository.",
        resume=False,
        model=None,
        provider=None,
        base_url=None,
        max_tokens=None,
        reasoning_effort=None,
    )

    assert result == "done"
    assert harness_options["cwd"] == str(workspace)
    assert harness_options["dsh_home"] == str(dsh_home)
    assert harness_options["profile"] == "sdk"
    assert inherited_credentials == {
        "token": "dsh-github-token",
        "ssh_auth_sock": "/tmp/ssh-agent.sock",
    }
    assert tasks.os.environ["DSH_PERMISSION_MODE"] == "danger-full-access"


def test_dsh_forwards_sdk_notifications_to_the_observer(tmp_path, monkeypatch):
    observed_notifications = []
    notification = SimpleNamespace(
        method="session.event",
        payload={
            "sessionId": "workflow-step-1",
            "event": {"type": "turn/start", "seq": 1, "data": {"turn": 1}},
        },
    )

    class FakeHarness:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id, on_notification=None):
            assert prompt == "Inspect the project."
            assert session_id == "workflow-step-1"
            on_notification(notification)
            return SimpleNamespace(finish_reason="completed", final_response="done")

    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    result = tasks._run_dsh(
        dsh_home=tmp_path / "dsh-home",
        workspace=tmp_path / "workspace",
        session_id="workflow-step-1",
        prompt="Inspect the project.",
        resume=False,
        model=None,
        provider=None,
        base_url=None,
        max_tokens=None,
        reasoning_effort=None,
        notification_handler=observed_notifications.append,
    )

    assert result == "done"
    assert observed_notifications == [notification]


def test_github_credentials_scopes_key_file_and_token_to_execution(monkeypatch):
    execution_uuid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")
    monkeypatch.setenv("GITHUB_TOKEN", "previous-token")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    monkeypatch.setattr(
        "dsh_worker.tasks.WorkerApiClient.github_credentials",
        lambda self, project_id: {
            "github_ssh_private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\nkey",
            "github_token": "project-token",
        },
    )
    monkeypatch.setattr(
        "dsh_worker.tasks._ensure_github_known_hosts", lambda: Path("/tmp/ssh/known_hosts")
    )

    with tasks._github_credentials("project-1", execution_uuid):
        assert tasks.os.environ["GITHUB_TOKEN"] == "project-token"
        assert tasks.os.environ["GH_TOKEN"] == "project-token"
        command = tasks.os.environ["GIT_SSH_COMMAND"]
        assert "StrictHostKeyChecking=yes" in command
        assert "UserKnownHostsFile=/tmp/ssh/known_hosts" in command
        key_file = Path(command.split()[2])
        assert key_file.read_text(encoding="utf-8").strip().endswith("key")
        assert oct(key_file.stat().st_mode & 0o777) == "0o600"
        key_dir = key_file.parent

    assert tasks.os.environ["GITHUB_TOKEN"] == "previous-token"
    assert "GH_TOKEN" not in tasks.os.environ
    assert "GIT_SSH_COMMAND" not in tasks.os.environ
    assert not key_dir.exists()


def test_github_credentials_writes_dsh_home_files_and_removes_them(tmp_path, monkeypatch):
    execution_uuid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")
    monkeypatch.setattr(
        "dsh_worker.tasks.WorkerApiClient.github_credentials",
        lambda self, project_id: {
            "github_ssh_private_key": "-----BEGIN OPENSSH PRIVATE KEY-----\nkey",
            "github_token": "project-token",
        },
    )
    monkeypatch.setattr(
        "dsh_worker.tasks._ensure_github_known_hosts", lambda: Path("/tmp/ssh/known_hosts")
    )
    dsh_home = tmp_path / "dsh-home"

    with tasks._github_credentials("project-1", execution_uuid, dsh_home=dsh_home):
        hosts_file = dsh_home / ".gh-config" / "hosts.yml"
        key_file = dsh_home / ".ssh" / "id"
        assert "oauth_token: project-token" in hosts_file.read_text(encoding="utf-8")
        assert oct(hosts_file.stat().st_mode & 0o777) == "0o600"
        assert key_file.read_text(encoding="utf-8").strip().endswith("key")
        assert oct(key_file.stat().st_mode & 0o777) == "0o600"

    assert not (dsh_home / ".gh-config").exists()
    assert not (dsh_home / ".ssh").exists()


def test_github_credentials_without_project_id_leaves_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(
        "dsh_worker.tasks.WorkerApiClient.github_credentials",
        lambda self, project_id: (_ for _ in ()).throw(AssertionError("must not fetch")),
    )

    with tasks._github_credentials(None, uuid.uuid4()):
        assert "GITHUB_TOKEN" not in tasks.os.environ


def test_github_credentials_fetch_failure_is_best_effort(monkeypatch):
    def fail(self, project_id):
        raise RuntimeError("backend unavailable")

    monkeypatch.setattr("dsh_worker.tasks.WorkerApiClient.github_credentials", fail)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    with tasks._github_credentials("project-1", uuid.uuid4()):
        assert "GITHUB_TOKEN" not in tasks.os.environ


def test_openai_completions_uses_pi_ai_provider(tmp_path, monkeypatch):
    harness_options = {}
    install_calls = []

    class FakeHarness:
        def __init__(self, **kwargs):
            harness_options.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id, on_notification=None):
            return SimpleNamespace(finish_reason="completed", final_response="done")

    def fake_subprocess_run(command, **kwargs):
        install_calls.append((command, kwargs))
        return SimpleNamespace(returncode=0)

    dsh_home = tmp_path / "dsh-home"
    monkeypatch.delenv("DSH_PROFILE", raising=False)
    monkeypatch.setenv("DSH_API_PROTOCOL", "openai-completions")
    monkeypatch.setenv("DSH_OPENAI_COMPAT_PROVIDER", "my-gateway")
    monkeypatch.setenv("DSH_PROVIDER_BASE_URL", "https://gateway.example/v1")
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", "gateway-secret")
    monkeypatch.setenv("DSH_OPENAI_COMPAT_MAX_TOKENS_FIELD", "max_tokens")
    monkeypatch.setenv("DSH_MODEL_CONTEXT_WINDOW", "131072")
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(tasks.subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(tasks, "DeepSeekHarness", FakeHarness)

    result = tasks._run_dsh(
        dsh_home=dsh_home,
        workspace=tmp_path / "workspace",
        session_id="workflow-step-1",
        prompt="Create the project repository.",
        resume=False,
        model="gateway-model",
        provider=None,
        base_url=None,
        max_tokens=OPENAI_COMPAT_MAX_TOKENS,
        reasoning_effort=None,
    )

    assert result == "done"
    assert harness_options["provider"] == "my-gateway"
    assert harness_options["model"] == "gateway-model"
    assert harness_options["max_tokens"] == OPENAI_COMPAT_MAX_TOKENS
    assert "base_url" not in harness_options
    assert "api_key" not in harness_options
    plugin_calls = [call for call in install_calls if call[0][:2] == ["dsh", "plugin"]]
    assert len(plugin_calls) == 1
    command, install_options = plugin_calls[0]
    assert command == [
        "dsh",
        "plugin",
        "--profile",
        "sdk",
        "add",
        tasks.OPENAI_COMPAT_PLUGIN,
    ]
    assert install_options["env"]["DSH_HOME"] == str(dsh_home)

    patch_path = Path(harness_options["patches"][0])
    patch = patch_path.read_text(encoding="utf-8")
    assert 'provider: "my-gateway"' in patch
    assert 'api: "openai-completions"' in patch
    assert 'baseURL: "https://gateway.example/v1"' in patch
    assert 'apiKeyEnv: "OPENAI_COMPAT_API_KEY"' in patch
    assert 'maxTokensField: "max_tokens"' in patch
    assert "maxTokens: 4096" in patch
    assert "contextWindow: 131072" in patch


def test_openai_completions_installs_adapter_only_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(
        tasks.subprocess,
        "run",
        lambda *args, **kwargs: calls.append(args) or SimpleNamespace(returncode=0),
    )

    tasks._ensure_openai_compat_plugin(tmp_path, "sdk")
    tasks._ensure_openai_compat_plugin(tmp_path, "sdk")

    plugin_calls = [call for call in calls if call[0][:2] == ["dsh", "plugin"]]
    assert len(plugin_calls) == 1


@pytest.mark.parametrize(
    ("environment", "expected_error"),
    [
        ({"DSH_API_PROTOCOL": "unknown"}, "DSH_API_PROTOCOL"),
        (
            {"DSH_API_PROTOCOL": "openai-completions", "DSH_PROVIDER_BASE_URL": ""},
            "DSH_PROVIDER_BASE_URL",
        ),
    ],
)
def test_invalid_dsh_api_protocol_configuration_fails(
    tmp_path, monkeypatch, environment, expected_error
):
    monkeypatch.delenv("DSH_PROVIDER_BASE_URL", raising=False)
    monkeypatch.delenv("DSH_API_PROTOCOL", raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError, match=expected_error):
        tasks._run_dsh(
            dsh_home=tmp_path / "dsh-home",
            workspace=tmp_path / "workspace",
            session_id="workflow-step-1",
            prompt="Implement the task",
            resume=False,
            model=None,
            provider=None,
            base_url=None,
            max_tokens=None,
            reasoning_effort=None,
        )


def test_dsh_incomplete_response_is_not_reported_as_success(tmp_path, monkeypatch):
    class FakeHarness:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id, on_notification=None):
            return SimpleNamespace(finish_reason="max-tokens", final_response="partial")

    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    with pytest.raises(RuntimeError, match="finish_reason=max-tokens"):
        tasks._run_dsh(
            dsh_home=tmp_path / "dsh-home",
            workspace=tmp_path / "workspace",
            session_id="workflow-step-1",
            prompt="Implement the task",
            resume=False,
            model=None,
            provider=None,
            base_url=None,
            max_tokens=None,
            reasoning_effort=None,
        )


def test_dsh_resume_uses_saved_session(tmp_path, monkeypatch):
    class FakeSession:
        def run(self, prompt):
            assert "Continue the original task" in prompt
            return SimpleNamespace(finish_reason="completed", final_response="resumed")

    class FakeHarness:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def resume_session(self, session_id, options):
            assert session_id == "workflow-step-1"
            assert options == {"permission_mode": "workspace-write"}
            return FakeSession()

    monkeypatch.setenv("DSH_PERMISSION_MODE", "workspace-write")
    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    assert (
        tasks._run_dsh(
            dsh_home=tmp_path / "dsh-home",
            workspace=tmp_path / "workspace",
            session_id="workflow-step-1",
            prompt="Original prompt",
            resume=True,
            model=None,
            provider=None,
            base_url=None,
            max_tokens=None,
            reasoning_effort=None,
        )
        == "resumed"
    )


def test_task_only_prepares_workspace_and_relays_dsh_result(tmp_path, monkeypatch):
    step_id = str(uuid.uuid4())
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(tmp_path / "workspaces"))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))

    with (
        patch(
            "dsh_worker.tasks._run_dsh",
            return_value=(
                'Готово.\n<!-- AGENT_FORGE_RESULT: {"repository_url": '
                '"https://github.com/owner/project", "branch": "agent-forge/task"} -->'
            ),
        ) as run_dsh,
        patch("dsh_worker.tasks.report_event") as report_event,
    ):
        result = tasks.execute_workflow_step(
            step_id=step_id,
            prompt="Create the project repository.",
        )

    workspace = tmp_path / "workspaces" / "sessions" / step_id
    assert result["result"].startswith("Готово.")
    assert result["workspace"] == str(workspace)
    assert run_dsh.call_args.kwargs["workspace"] == workspace
    state_file = tmp_path / "workspaces" / ".state" / f"{step_id}.json"
    assert list(workspace.iterdir()) == []
    assert tasks._read_state(state_file)["status"] == "completed"
    event_types = [call.kwargs["event_type"] for call in report_event.call_args_list]
    assert event_types == ["dsh.started", "dsh.completed"]
    assert report_event.call_args_list[-1].kwargs["payload"]["result"] == result["result"]


def test_project_sessions_use_separate_workspaces_and_leave_legacy_data_untouched(
    tmp_path, monkeypatch
):
    project_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    legacy_workspace = workspaces / "projects" / project_id
    legacy_workspace.mkdir(parents=True)
    marker = legacy_workspace / "existing-project-file.txt"
    marker.write_text("legacy data", encoding="utf-8")
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))

    session_workspaces = []
    for _ in range(2):
        step_id = str(uuid.uuid4())
        with (
            patch("dsh_worker.tasks._run_dsh", return_value="Задание завершено.") as run_dsh,
            patch("dsh_worker.tasks.report_event"),
        ):
            result = tasks.execute_workflow_step(
                step_id=step_id,
                project_id=project_id,
                prompt="Work on the project.",
            )
        workspace = workspaces / "sessions" / step_id
        session_workspaces.append(workspace)
        assert result["workspace"] == str(workspace)
        assert run_dsh.call_args.kwargs["workspace"] == workspace
        assert (workspaces / f".{step_id}.lock").exists()
        assert (workspaces / ".state" / f"{step_id}.json").exists()

    assert session_workspaces[0] != session_workspaces[1]
    assert all(path.exists() for path in session_workspaces)
    assert marker.read_text(encoding="utf-8") == "legacy data"
    assert not (workspaces / f".project-{project_id}.lock").exists()


def test_new_session_refuses_a_non_empty_workspace_without_recovery_state(tmp_path, monkeypatch):
    step_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    workspace = workspaces / "sessions" / step_id
    workspace.mkdir(parents=True)
    marker = workspace / "unexpected.txt"
    marker.write_text("do not overwrite", encoding="utf-8")
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))

    with (
        patch("dsh_worker.tasks.report_event"),
        pytest.raises(RuntimeError, match="Session workspace contains data"),
    ):
        tasks.execute_workflow_step(
            step_id=step_id,
            project_id=str(uuid.uuid4()),
            prompt="Inspect the project.",
        )
    assert marker.read_text(encoding="utf-8") == "do not overwrite"


def test_in_flight_legacy_project_session_resumes_in_its_original_workspace(tmp_path, monkeypatch):
    step_id = str(uuid.uuid4())
    project_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    legacy_workspace = workspaces / "projects" / project_id
    legacy_workspace.mkdir(parents=True)
    (legacy_workspace / "tracked-file.txt").write_text("legacy", encoding="utf-8")
    state_file = workspaces / ".state" / f"{step_id}.json"
    state_file.parent.mkdir(parents=True)
    state_file.write_text(
        json.dumps({"status": "running", "session_id": f"workflow-step-{step_id}"}),
        encoding="utf-8",
    )
    dsh_home = tmp_path / "dsh-home" / step_id
    dsh_home.mkdir(parents=True)
    (dsh_home / "session.jsonl").write_text("saved session", encoding="utf-8")
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))

    with (
        patch("dsh_worker.tasks._run_dsh", return_value="Продолжено.") as run_dsh,
        patch("dsh_worker.tasks.report_event"),
    ):
        tasks.execute_workflow_step(
            step_id=step_id,
            project_id=project_id,
            prompt="Continue the task.",
        )
    assert run_dsh.call_args.kwargs["workspace"] == legacy_workspace
    assert (workspaces / f".project-{project_id}.lock").exists()
    assert (legacy_workspace / "tracked-file.txt").read_text(encoding="utf-8") == "legacy"


def test_simulated_dsh_api_access_check_answers_ok(tmp_path, monkeypatch):
    """Simulate a DSH call that checks API access and answers OK."""
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(tmp_path / "workspaces"))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))
    received = {}

    class FakeHarness:
        def __init__(self, **kwargs):
            received["options"] = kwargs

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id, on_notification=None):
            received["prompt"] = prompt
            received["session_id"] = session_id
            return SimpleNamespace(finish_reason="completed", final_response="OK")

    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    with (
        patch("dsh_worker.tasks.report_event") as report_event,
        patch("dsh_worker.tasks.report_prompt") as report_prompt,
    ):
        result = tasks.execute_workflow_step(
            step_id=str(uuid.uuid4()),
            prompt="Проверь доступ к API и ответь OK.",
        )

    assert received["prompt"] == "Проверь доступ к API и ответь OK."
    assert report_prompt.call_args.kwargs["prompt"] == "Проверь доступ к API и ответь OK."
    assert report_prompt.call_args.kwargs["prompt_type"] == "task"
    assert result["result"] == "OK"
    event_types = [call.kwargs["event_type"] for call in report_event.call_args_list]
    assert event_types == ["dsh.started", "dsh.completed"]
    completed = report_event.call_args_list[-1].kwargs
    assert completed["message"] == "OK"
    assert completed["payload"]["result"] == "OK"


def test_celery_task_has_graceful_and_hard_time_limits():
    soft_limit = tasks.execute_workflow_step.soft_time_limit
    assert soft_limit is not None
    assert tasks.execute_workflow_step.time_limit == soft_limit + TIME_LIMIT_GRACE_SECONDS


def test_cleanup_removes_only_django_approved_workspace_data(tmp_path, monkeypatch):
    step_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    dsh_home = tmp_path / "dsh-home"
    workspace = workspaces / "sessions" / step_id
    legacy_task_workspace = workspaces / step_id
    project_workspace = workspaces / "projects" / str(uuid.uuid4())
    session_home = dsh_home / step_id
    state_file = workspaces / ".state" / f"{step_id}.json"
    workspace.mkdir(parents=True)
    legacy_task_workspace.mkdir(parents=True)
    project_workspace.mkdir(parents=True)
    (project_workspace / "README.md").write_text("persistent", encoding="utf-8")
    session_home.mkdir(parents=True)
    state_file.parent.mkdir()
    (workspace / ".git").mkdir()
    (session_home / "session.jsonl").write_text("session", encoding="utf-8")
    state_file.write_text('{"status":"completed"}', encoding="utf-8")
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(dsh_home))
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")

    with (
        patch(
            "dsh_worker.tasks.WorkerApiClient.cleanup_candidates",
            return_value=([step_id], []),
        ),
        patch(
            "dsh_worker.tasks.WorkerApiClient.acknowledge_workspace_cleanup",
            return_value=1,
        ) as acknowledge,
    ):
        assert tasks.cleanup_workspaces() == 1

    acknowledge.assert_called_once_with([step_id], [])
    assert not workspace.exists()
    assert not legacy_task_workspace.exists()
    assert project_workspace.exists()
    assert (project_workspace / "README.md").read_text(encoding="utf-8") == "persistent"
    assert not session_home.exists()
    assert not state_file.exists()


def test_cleanup_skips_a_workspace_with_an_active_file_lock(tmp_path, monkeypatch):
    step_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    workspace = workspaces / "sessions" / step_id
    workspace.mkdir(parents=True)
    lock_path = workspaces / f".{step_id}.lock"
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")

    with lock_path.open("a", encoding="utf-8") as active_lock:
        fcntl.flock(active_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with (
            patch(
                "dsh_worker.tasks.WorkerApiClient.cleanup_candidates",
                return_value=([step_id], []),
            ),
            patch(
                "dsh_worker.tasks.WorkerApiClient.acknowledge_workspace_cleanup",
            ) as acknowledge,
        ):
            assert tasks.cleanup_workspaces() == 0

    acknowledge.assert_not_called()
    assert workspace.exists()


def test_execute_workflow_task_reports_events_with_task_kind(tmp_path, monkeypatch):
    task_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")

    reported = []

    def fake_run_dsh(**kwargs):
        assert kwargs["session_id"] == f"workflow-task-{task_id}"
        return "Task result."

    with (
        patch("dsh_worker.tasks.report_event", side_effect=lambda **kw: reported.append(kw)),
        patch("dsh_worker.tasks._run_dsh", side_effect=fake_run_dsh),
    ):
        result = tasks.execute_workflow_task(
            task_id=task_id,
            prompt="Do the work.",
        )

    assert result["result"] == "Task result."
    assert [event["event_type"] for event in reported] == ["dsh.started", "dsh.completed"]
    assert all(event.get("kind") == "task" for event in reported)
    assert all(event["step_id"] == task_id for event in reported)
    assert (workspaces / ".state" / f"{task_id}.json").exists()


def test_cleanup_removes_task_workspace_and_acknowledges_task_ids(tmp_path, monkeypatch):
    task_id = str(uuid.uuid4())
    workspaces = tmp_path / "workspaces"
    workspace = workspaces / task_id
    workspace.mkdir(parents=True)
    monkeypatch.setenv("DSH_WORKSPACES_DIR", str(workspaces))
    monkeypatch.setenv("DSH_HOME", str(tmp_path / "dsh-home"))
    monkeypatch.setenv("DSH_WORKER_API_URL", "http://backend:8000/api/internal/v1/worker/")
    monkeypatch.setenv("DSH_WORKER_API_TOKEN", "test-token")

    with (
        patch(
            "dsh_worker.tasks.WorkerApiClient.cleanup_candidates",
            return_value=([], [task_id]),
        ),
        patch(
            "dsh_worker.tasks.WorkerApiClient.acknowledge_workspace_cleanup",
            return_value=1,
        ) as acknowledge,
    ):
        assert tasks.cleanup_workspaces() == 1

    acknowledge.assert_called_once_with([], [task_id])
    assert not workspace.exists()
