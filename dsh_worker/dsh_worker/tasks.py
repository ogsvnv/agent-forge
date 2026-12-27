"""Execute one workflow step inside an isolated DSH runtime."""

import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any

from deepseek_harness import DeepSeekHarness

from dsh_worker.celery import app
from dsh_worker.events import report_event

GITHUB_SSH_URL = re.compile(
    r"^(?:git@github\.com:|ssh://git@github\.com/)"
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?$"
)


def validate_repository_url(repository_url: str) -> str:
    """Accept SSH URLs for GitHub repositories only."""
    if not GITHUB_SSH_URL.fullmatch(repository_url):
        raise ValueError("repository_url must be an SSH URL for github.com")
    return repository_url


def _git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        timeout=300,
    )
    return result.stdout.strip()


@app.task(
    bind=True,
    name="dsh_worker.tasks.execute_workflow_step",
    acks_late=True,
    reject_on_worker_lost=True,
)
def execute_workflow_step(  # noqa: PLR0913, PLR0915
    self: Any,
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
) -> dict[str, str]:
    """Clone a repository, run DSH, and push the result to a task branch."""
    step_uuid = uuid.UUID(step_id)
    task_id = str(self.request.id or uuid.uuid4())
    workspace_root = Path(os.getenv("DSH_WORKSPACES_DIR", "/workspaces"))
    workspace = workspace_root / f"{step_uuid}-{task_id}"
    repository = workspace / "repository"
    dsh_home = Path(os.getenv("DSH_HOME", "/dsh-home")) / f"{step_uuid}-{task_id}"
    event_id = task_id
    report_event(
        step_id=str(step_uuid),
        event_type="dsh.started",
        message="DSH начал выполнение задачи.",
        event_id=f"{event_id}:started",
    )

    try:
        repository_url = validate_repository_url(repository_url)
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", base_branch) or base_branch.startswith("-"):
            raise ValueError("Invalid base_branch")
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        if not os.environ.get("SSH_AUTH_SOCK"):
            raise RuntimeError("GitHub SSH authentication is not configured")

        workspace.mkdir(parents=True, exist_ok=False)
        dsh_home.mkdir(parents=True, exist_ok=False)
        _git(
            "clone",
            "--depth",
            "1",
            "--single-branch",
            "--branch",
            base_branch,
            repository_url,
            str(repository),
        )
        branch_name = f"agent-forge/workflow-{step_uuid}"
        _git("switch", "-c", branch_name, cwd=repository)

        harness_options: dict[str, Any] = {
            "provider": provider or os.getenv("DSH_PROVIDER", "deepseek-official"),
            "model": model or os.getenv("DSH_MODEL", "deepseek-v4-flash"),
            "cwd": str(repository),
            "dsh_home": str(dsh_home),
            "profile": os.getenv("DSH_PROFILE", "sdk-minimal"),
        }
        effective_base_url = base_url or os.getenv("DEEPSEEK_BASE_URL")
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if effective_base_url:
            harness_options["base_url"] = effective_base_url
        if api_key:
            harness_options["api_key"] = api_key
        if max_tokens is not None:
            harness_options["max_tokens"] = max_tokens
        if reasoning_effort:
            harness_options["reasoning_effort"] = reasoning_effort

        with DeepSeekHarness(**harness_options) as harness:
            result = harness.run(prompt, session_id=f"workflow-step-{step_uuid}")
        if result.finish_reason == "error":
            raise RuntimeError("DSH reported an unsuccessful execution")
        final_response = result.final_response or ""

        _git("add", "--all", cwd=repository)
        changed = (
            subprocess.run(
                ["git", "diff", "--cached", "--quiet"],
                cwd=repository,
                check=False,
                capture_output=True,
            ).returncode
            == 1
        )
        commit_sha = ""
        if changed:
            _git("config", "user.name", os.getenv("GIT_AUTHOR_NAME", "Agent Forge"), cwd=repository)
            _git(
                "config",
                "user.email",
                os.getenv("GIT_AUTHOR_EMAIL", "agent-forge@users.noreply.github.com"),
                cwd=repository,
            )
            _git("commit", "-m", f"feat: implement workflow step {step_uuid}", cwd=repository)
            commit_sha = _git("rev-parse", "HEAD", cwd=repository)
            _git("push", "--set-upstream", "origin", branch_name, cwd=repository)

        payload = {
            "session_id": f"workflow-step-{step_uuid}",
            "branch": branch_name,
            "commit_sha": commit_sha,
            "workspace": str(repository),
        }
        report_event(
            step_id=str(step_uuid),
            event_type="dsh.completed",
            message="DSH завершил задачу." if not final_response else final_response[:500],
            event_id=f"{event_id}:completed",
            payload=payload,
        )
        return {"branch": branch_name, "commit_sha": commit_sha, "workspace": str(repository)}
    except Exception as exc:
        report_event(
            step_id=str(step_uuid),
            event_type="dsh.failed",
            message=f"Ошибка DSH: {type(exc).__name__}: {exc}"[:500],
            event_id=f"{event_id}:failed",
        )
        raise
