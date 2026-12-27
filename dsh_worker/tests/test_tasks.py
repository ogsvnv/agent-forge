import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from dsh_worker.tasks import (
    _commit_and_push,
    _read_state,
    _write_state,
    validate_repository_url,
)


@pytest.mark.parametrize(
    "repository_url",
    [
        "git@github.com:owner/repository.git",
        "ssh://git@github.com/owner/repository.git",
    ],
)
def test_accepts_github_ssh_urls(repository_url):
    assert validate_repository_url(repository_url) == repository_url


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
        validate_repository_url(repository_url)


def test_execution_state_is_written_atomically_and_read_back(tmp_path):
    state_file = tmp_path / "execution.json"
    expected = {"status": "completed", "session_id": "workflow-step-1"}

    _write_state(state_file, expected)

    assert _read_state(state_file) == expected
    assert json.loads(state_file.read_text(encoding="utf-8")) == expected
    assert list(tmp_path.iterdir()) == [state_file]


def test_missing_execution_state_is_new(tmp_path):
    assert _read_state(tmp_path / "execution.json") == {"status": "new"}


def test_invalid_execution_state_fails_closed(tmp_path):
    state_file = tmp_path / "execution.json"
    state_file.write_text("{broken", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Cannot read workflow recovery state"):
        _read_state(state_file)


def test_commit_and_push_is_idempotent_when_no_changes_are_staged(tmp_path):
    repository = tmp_path / "repository"
    repository.mkdir()
    step_uuid = __import__("uuid").UUID("00000000-0000-0000-0000-000000000001")
    with (
        patch("dsh_worker.tasks._git", side_effect=["", "abc123"]) as git,
        patch("dsh_worker.tasks.subprocess.run") as run,
    ):
        run.return_value.returncode = 0
        assert _commit_and_push(repository, "agent-forge/workflow-1", step_uuid) == "abc123"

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
    step_uuid = __import__("uuid").UUID("00000000-0000-0000-0000-000000000001")
    with (
        patch(
            "dsh_worker.tasks._git",
            side_effect=["", "", "", "", "abc123"],
        ) as git,
        patch("dsh_worker.tasks.subprocess.run") as run,
    ):
        run.return_value.returncode = 1
        assert _commit_and_push(repository, "agent-forge/workflow-1", step_uuid) == "abc123"

    commands = [call.args for call in git.call_args_list]
    assert ("commit", "-m", f"feat: implement workflow step {step_uuid}") in commands
    assert commands[-1] == (
        "push",
        "--set-upstream",
        "origin",
        "agent-forge/workflow-1",
    )
