import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from dsh_worker import tasks

EXPECTED_REPOSITORY_API_CALLS = 3

TIME_LIMIT_GRACE_SECONDS = 60


@pytest.mark.parametrize(
    "repository_url",
    [
        "git@github.com:owner/repository.git",
        "ssh://git@github.com/owner/repository.git",
    ],
)
def test_accepts_github_ssh_urls(repository_url):
    assert tasks.validate_repository_url(repository_url) == repository_url


@pytest.mark.parametrize(
    "repository_url",
    [
        "https://github.com/owner/repository.git",
        "git@gitlab.com:owner/repository.git",
        "git@github.com:owner/repository.git;touch /tmp/pwned",
    ],
)
def test_rejects_non_github_and_https_urls(repository_url):
    with pytest.raises(ValueError, match="SSH URL for github.com"):
        tasks.validate_repository_url(repository_url)


def test_repository_clone_keeps_parent_commit_for_review(tmp_path):
    workspace = tmp_path / "workspace"
    repository = workspace / "repository"
    with (
        patch("dsh_worker.tasks._git", side_effect=["", "", ""]) as git,
        patch("dsh_worker.tasks.subprocess.run") as run,
    ):
        run.return_value.stdout = ""
        tasks._prepare_repository(
            "git@github.com:owner/repository.git",
            "main",
            workspace,
            repository,
            "agent-forge/workflow-review",
        )

    clone_args = git.call_args_list[0].args
    assert clone_args[:6] == (
        "clone",
        "--depth",
        "2",
        "--single-branch",
        "--branch",
        "main",
    )
    assert git.call_args_list[-1].args == (
        "switch",
        "-c",
        "agent-forge/workflow-review",
    )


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


def test_repository_created_state_is_recoverable(tmp_path):
    state_file = tmp_path / "execution.json"
    expected = {
        "status": "repository_created",
        "session_id": "workflow-step-1",
        "repository_url": "git@github.com:owner/project.git",
        "default_branch": "main",
    }
    tasks._write_state(state_file, expected)
    assert tasks._read_state(state_file) == expected


def test_create_github_repository_is_private_and_initialized_with_readme(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-secret")
    created = {
        "ssh_url": "git@github.com:ogsvnv/my-project.git",
        "html_url": "https://github.com/ogsvnv/my-project",
        "default_branch": "main",
    }
    with patch(
        "dsh_worker.tasks._github_api_request",
        side_effect=[{"login": "ogsvnv"}, created],
    ) as request:
        result = tasks._create_github_repository(
            project_id="12345678-1234-5678-1234-567812345678",
            project_name="My Project",
            project_description="A new application.",
        )

    assert result == created
    method, path, payload = request.call_args_list[1].args
    assert (method, path) == ("POST", "/user/repos")
    assert payload["name"] == "my-project"
    assert payload["private"] is True
    assert payload["auto_init"] is True
    assert "12345678-1234-5678-1234-567812345678" in payload["description"]


def test_create_github_repository_transliterates_cyrillic_project_name(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-secret")
    created = {
        "ssh_url": "git@github.com:ogsvnv/moy-proekt.git",
        "html_url": "https://github.com/ogsvnv/moy-proekt",
        "default_branch": "main",
    }
    with patch(
        "dsh_worker.tasks._github_api_request",
        side_effect=[{"login": "ogsvnv"}, created],
    ) as request:
        result = tasks._create_github_repository(
            project_id="12345678-1234-5678-1234-567812345678",
            project_name="Мой проект",
        )

    assert result == created
    assert request.call_args_list[1].args[2]["name"] == "moy-proekt"


def test_create_github_repository_reuses_repository_created_by_same_project(monkeypatch):
    project_id = "12345678-1234-5678-1234-567812345678"
    marker = f"Agent Forge project: {project_id}"
    existing = {
        "description": f"{marker} | project details",
        "ssh_url": "git@github.com:ogsvnv/my-project.git",
        "html_url": "https://github.com/ogsvnv/my-project",
        "default_branch": "main",
    }
    monkeypatch.setenv("GITHUB_TOKEN", "test-secret")
    with patch(
        "dsh_worker.tasks._github_api_request",
        side_effect=[
            {"login": "ogsvnv"},
            tasks.GitHubApiError(422, "name already exists"),
            existing,
        ],
    ) as request:
        result = tasks._create_github_repository(project_id, "My Project")

    assert result == existing
    assert request.call_count == EXPECTED_REPOSITORY_API_CALLS
    assert request.call_args_list[2].args == ("GET", "/repos/ogsvnv/my-project")


def test_create_github_repository_requires_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="GITHUB_TOKEN"):
        tasks._create_github_repository("project-id", "My Project")


def test_invalid_execution_state_fails_closed(tmp_path):
    state_file = tmp_path / "execution.json"
    state_file.write_text("{broken", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Cannot read workflow recovery state"):
        tasks._read_state(state_file)


def test_non_object_execution_state_fails_closed(tmp_path):
    state_file = tmp_path / "execution.json"
    state_file.write_text("[]", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Unsupported workflow recovery state"):
        tasks._read_state(state_file)


def test_saved_dsh_data_is_detected_without_removing_it(tmp_path):
    dsh_home = tmp_path / "dsh-home"
    dsh_home.mkdir()
    assert not tasks._has_saved_dsh_data(dsh_home)

    session_file = dsh_home / "session.jsonl"
    session_file.write_text("session", encoding="utf-8")

    assert tasks._has_saved_dsh_data(dsh_home)
    assert session_file.read_text(encoding="utf-8") == "session"


def test_commit_and_push_is_idempotent_when_no_changes_are_staged(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()
    step_uuid = uuid.UUID("00000000-0000-0000-0000-000000000001")
    with (
        patch("dsh_worker.tasks._git", side_effect=["", "abc123", ""]) as git,
        patch("dsh_worker.tasks.subprocess.run") as run,
    ):
        run.return_value.returncode = 0
        assert tasks._commit_and_push(repository, "agent-forge/workflow-1", step_uuid) == "abc123"

    assert git.call_args_list[0].args == ("add", "--all")
    assert git.call_args_list[-1].args == (
        "push",
        "--set-upstream",
        "origin",
        "agent-forge/workflow-1",
    )


def test_commit_and_push_commits_when_staged_changes_exist(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()
    step_uuid = uuid.UUID("00000000-0000-0000-0000-000000000001")
    with (
        patch(
            "dsh_worker.tasks._git",
            side_effect=["", "", "", "", "abc123", ""],
        ) as git,
        patch("dsh_worker.tasks.subprocess.run") as run,
    ):
        run.return_value.returncode = 1
        assert tasks._commit_and_push(repository, "agent-forge/workflow-1", step_uuid) == "abc123"

    commands = [call.args for call in git.call_args_list]
    assert ("commit", "-m", f"feat: implement workflow step {step_uuid}") in commands
    assert commands[-1] == (
        "push",
        "--set-upstream",
        "origin",
        "agent-forge/workflow-1",
    )


def test_dsh_uses_full_sdk_profile_and_default_permission_mode(tmp_path, monkeypatch):
    harness_options = {}
    inherited_github_token = []

    class FakeHarness:
        def __init__(self, **kwargs):
            harness_options.update(kwargs)
            inherited_github_token.append(tasks.os.environ.get("GITHUB_TOKEN"))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id):
            return SimpleNamespace(finish_reason="completed", final_response="done")

    monkeypatch.delenv("DSH_PROFILE", raising=False)
    monkeypatch.delenv("DSH_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "worker-secret")
    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    result = tasks._run_dsh(
        dsh_home=tmp_path / "dsh-home",
        repository=tmp_path / "repository",
        session_id="workflow-step-1",
        prompt="Implement the task",
        resume=False,
        model=None,
        provider=None,
        base_url=None,
        max_tokens=None,
        reasoning_effort=None,
    )

    assert result == "done"
    assert harness_options["profile"] == "sdk"
    assert inherited_github_token == [None]
    assert tasks.os.environ["GITHUB_TOKEN"] == "worker-secret"
    assert tasks.os.environ["DSH_PERMISSION_MODE"] == "danger-full-access"


def test_dsh_max_tokens_is_not_treated_as_success(tmp_path, monkeypatch):
    class FakeHarness:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def run(self, prompt, session_id):
            return SimpleNamespace(finish_reason="max-tokens", final_response="partial")

    monkeypatch.setattr("dsh_worker.tasks.DeepSeekHarness", FakeHarness)

    with pytest.raises(RuntimeError, match="finish_reason=max-tokens"):
        tasks._run_dsh(
            dsh_home=tmp_path / "dsh-home",
            repository=tmp_path / "repository",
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
            assert "Continue" in prompt or "Inspect" in prompt
            return SimpleNamespace(finish_reason="completed", final_response="done")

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
            repository=tmp_path / "repository",
            session_id="workflow-step-1",
            prompt="Original prompt",
            resume=True,
            model=None,
            provider=None,
            base_url=None,
            max_tokens=None,
            reasoning_effort=None,
        )
        == "done"
    )


def test_celery_task_has_graceful_and_hard_time_limits():
    soft_limit = tasks.execute_workflow_step.soft_time_limit
    assert soft_limit is not None
    assert tasks.execute_workflow_step.time_limit == soft_limit + TIME_LIMIT_GRACE_SECONDS
