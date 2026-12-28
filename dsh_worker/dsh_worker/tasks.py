"""Execute and recover workflow steps inside an isolated DSH runtime."""

import fcntl
import json
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from celery.exceptions import SoftTimeLimitExceeded
from deepseek_harness import DeepSeekHarness

from dsh_worker.celery import app
from dsh_worker.events import report_event

GITHUB_SSH_URL = re.compile(
    r"^(?:git@github\.com:|ssh://git@github\.com/)"
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?$"
)
SOFT_TIME_LIMIT_SECONDS = int(os.getenv("DSH_TASK_SOFT_TIME_LIMIT_SECONDS", "3600"))
if SOFT_TIME_LIMIT_SECONDS <= 0:
    raise RuntimeError("DSH_TASK_SOFT_TIME_LIMIT_SECONDS must be positive")
HARD_TIME_LIMIT_SECONDS = SOFT_TIME_LIMIT_SECONDS + 60
SUPPORTED_DSH_PERMISSION_MODES = frozenset({"read-only", "workspace-write", "danger-full-access"})


def _get_dsh_permission_mode() -> str:
    """Return and export the configured permission preset for the DSH runtime."""
    permission_mode = os.getenv("DSH_PERMISSION_MODE", "danger-full-access").strip()
    if permission_mode not in SUPPORTED_DSH_PERMISSION_MODES:
        supported_modes = ", ".join(sorted(SUPPORTED_DSH_PERMISSION_MODES))
        raise RuntimeError(f"DSH_PERMISSION_MODE must be one of: {supported_modes}")
    os.environ["DSH_PERMISSION_MODE"] = permission_mode
    return permission_mode


def validate_repository_url(repository_url: str) -> str:
    """Accept SSH URLs for GitHub repositories only."""
    if not GITHUB_SSH_URL.fullmatch(repository_url):
        raise ValueError("repository_url must be an SSH URL for github.com")
    return repository_url


GITHUB_API_URL = "https://api.github.com"
HTTP_UNPROCESSABLE_ENTITY = 422
HTTP_NOT_FOUND = 404
CYRILLIC_TRANSLITERATION = str.maketrans(
    {
        "а": "a",
        "б": "b",
        "в": "v",
        "г": "g",
        "д": "d",
        "е": "e",
        "ё": "yo",
        "ж": "zh",
        "з": "z",
        "и": "i",
        "й": "y",
        "к": "k",
        "л": "l",
        "м": "m",
        "н": "n",
        "о": "o",
        "п": "p",
        "р": "r",
        "с": "s",
        "т": "t",
        "у": "u",
        "ф": "f",
        "х": "kh",
        "ц": "ts",
        "ч": "ch",
        "ш": "sh",
        "щ": "shch",
        "ъ": "",
        "ы": "y",
        "ь": "",
        "э": "e",
        "ю": "yu",
        "я": "ya",
    }
)


class GitHubApiError(RuntimeError):
    """A sanitized GitHub API error without request credentials."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(f"GitHub API error ({status_code}): {message}")


def _github_api_request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call the GitHub API using the repository-creation token."""
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "GITHUB_TOKEN не настроен: Project Manager не может создать репозиторий."
        )

    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        f"{GITHUB_API_URL}{path}",
        data=body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            details = json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            details = {}
        message = details.get("message", "GitHub отклонил запрос.")
        raise GitHubApiError(error.code, str(message)) from error
    except URLError as error:
        raise RuntimeError(f"Не удалось подключиться к GitHub API: {error.reason}") from error

    if not isinstance(result, dict):
        raise RuntimeError("GitHub API вернул неожиданный формат ответа.")
    return result


def _create_github_repository(
    project_id: str,
    project_name: str,
    project_description: str = "",
) -> dict[str, Any]:
    """Create or safely recover the private, README-initialized project repository."""
    if not project_id or not project_name.strip():
        raise ValueError("Для создания репозитория нужны project_id и project_name.")

    owner_data = _github_api_request("GET", "/user")
    owner = owner_data.get("login")
    if not isinstance(owner, str) or not owner:
        raise RuntimeError("GitHub API не вернул владельца аккаунта.")

    transliterated_name = project_name.casefold().translate(CYRILLIC_TRANSLITERATION)
    base_name = re.sub(r"[^a-z0-9]+", "-", transliterated_name).strip("-")[:80].rstrip("-")
    project_suffix = re.sub(r"[^a-zA-Z0-9]", "", project_id)[:8].lower()
    if not base_name:
        base_name = f"agent-forge-{project_suffix}"
    candidates = (base_name, f"{base_name}-{project_suffix}")
    marker = f"Agent Forge project: {project_id}"
    description = f"{marker} | {project_description}".strip(" |")[:350]

    for repository_name in candidates:
        try:
            repository = _github_api_request(
                "POST",
                "/user/repos",
                {
                    "name": repository_name,
                    "description": description,
                    "private": True,
                    "auto_init": True,
                },
            )
        except GitHubApiError as error:
            if error.status_code != HTTP_UNPROCESSABLE_ENTITY:
                raise
            try:
                existing = _github_api_request("GET", f"/repos/{owner}/{repository_name}")
            except GitHubApiError as lookup_error:
                if lookup_error.status_code == HTTP_NOT_FOUND:
                    continue
                raise
            if marker in str(existing.get("description", "")):
                repository = existing
            else:
                continue

        if all(
            isinstance(repository.get(field), str) and repository[field]
            for field in ("ssh_url", "html_url", "default_branch")
        ):
            return repository
        raise RuntimeError("GitHub создал репозиторий, но не вернул URL или основную ветку.")

    raise RuntimeError(
        "Не удалось создать репозиторий: имя занято другим проектом. "
        "Переименуйте проект или задайте GitHub Repository вручную."
    )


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


def _read_state(state_file: Path) -> dict[str, Any]:
    if not state_file.exists():
        return {"status": "new"}
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read workflow recovery state: {state_file}") from exc
    if not isinstance(state, dict) or state.get("status") not in {
        "repository_created",
        "running",
        "completed",
        "pushed",
    }:
        raise RuntimeError(f"Unsupported workflow recovery state in {state_file}")
    return state


def _write_state(state_file: Path, state: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=state_file.parent,
            prefix=f".{state_file.name}.",
            delete=False,
        ) as temporary_file:
            temporary_path = temporary_file.name
            json.dump(state, temporary_file)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, state_file)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)


def _has_saved_dsh_data(dsh_home: Path) -> bool:
    """Return whether a DSH home contains data that must not be overwritten."""
    return dsh_home.exists() and any(dsh_home.iterdir())


def _prepare_repository(
    repository_url: str,
    base_branch: str,
    workspace: Path,
    repository: Path,
    branch_name: str,
) -> None:
    if repository.exists():
        if _git("remote", "get-url", "origin", cwd=repository) != repository_url:
            raise RuntimeError("Existing workspace belongs to a different Git repository")
    else:
        if workspace.exists():
            raise RuntimeError(
                f"Incomplete workspace exists at {workspace}; inspect it before retrying"
            )
        workspace.mkdir(parents=True)
        _git(
            "clone",
            "--depth",
            "2",
            "--single-branch",
            "--branch",
            base_branch,
            repository_url,
            str(repository),
        )

    local_branch = _git("branch", "--list", branch_name, cwd=repository)
    if local_branch:
        _git("switch", branch_name, cwd=repository)
        return

    remote_branch = subprocess.run(
        ["git", "ls-remote", "--heads", "origin", f"refs/heads/{branch_name}"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    ).stdout.strip()
    if remote_branch:
        _git("fetch", "origin", branch_name, cwd=repository)
        _git(
            "switch",
            "--track",
            "-c",
            branch_name,
            f"origin/{branch_name}",
            cwd=repository,
        )
    else:
        _git("switch", "-c", branch_name, cwd=repository)


def _run_dsh(  # noqa: PLR0913
    *,
    dsh_home: Path,
    repository: Path,
    session_id: str,
    prompt: str,
    resume: bool,
    model: str | None,
    provider: str | None,
    base_url: str | None,
    max_tokens: int | None,
    reasoning_effort: str | None,
) -> str:
    harness_options: dict[str, Any] = {
        "provider": provider or os.getenv("DSH_PROVIDER", "deepseek-official"),
        "model": model or os.getenv("DSH_MODEL", "deepseek-v4-flash"),
        "cwd": str(repository),
        "dsh_home": str(dsh_home),
        "profile": os.getenv("DSH_PROFILE", "sdk"),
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

    permission_mode = _get_dsh_permission_mode()
    github_token = os.environ.pop("GITHUB_TOKEN", None)
    try:
        with DeepSeekHarness(**harness_options) as harness:
            if resume:
                session = harness.resume_session(
                    session_id,
                    {"permission_mode": permission_mode},
                )
                result = session.run(
                    "Inspect the existing changes and session history, then finish only remaining "
                    "parts of the original task. Do not repeat completed actions."
                )
            else:
                result = harness.run(prompt, session_id=session_id)
    finally:
        if github_token is not None:
            os.environ["GITHUB_TOKEN"] = github_token

    if result.finish_reason != "completed":
        reason = result.finish_reason or "missing finish reason"
        raise RuntimeError(f"DSH did not complete the task (finish_reason={reason})")
    return result.final_response or ""


def _commit_and_push(repository: Path, branch_name: str, step_uuid: uuid.UUID) -> str:
    _git("add", "--all", cwd=repository)
    diff = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        cwd=repository,
        check=False,
        capture_output=True,
        timeout=60,
    )
    if diff.returncode not in {0, 1}:
        raise RuntimeError("Unable to inspect staged Git changes")
    if diff.returncode == 1:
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
    return commit_sha


@app.task(
    bind=True,
    name="dsh_worker.tasks.execute_workflow_step",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=SOFT_TIME_LIMIT_SECONDS,
    time_limit=HARD_TIME_LIMIT_SECONDS,
)
def execute_workflow_step(  # noqa: PLR0912, PLR0913, PLR0915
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
    create_repository: bool = False,
    project_id: str = "",
    project_name: str = "",
    project_description: str = "",
) -> dict[str, str]:
    """Clone or resume a workflow workspace, run DSH, and push its task branch."""
    step_uuid = uuid.UUID(step_id)
    task_id = str(self.request.id or uuid.uuid4())
    workspace_root = Path(os.getenv("DSH_WORKSPACES_DIR", "/workspaces"))
    workspace = workspace_root / str(step_uuid)
    repository = workspace / "repository"
    state_file = workspace / "execution.json"
    dsh_home = Path(os.getenv("DSH_HOME", "/dsh-home")) / str(step_uuid)
    session_id = f"workflow-step-{step_uuid}"
    branch_name = f"agent-forge/workflow-{step_uuid}"
    lock_path = workspace_root / f".{step_uuid}.lock"

    try:
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", base_branch) or base_branch.startswith("-"):
            raise ValueError("Invalid base_branch")
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        if not os.environ.get("SSH_AUTH_SOCK"):
            raise RuntimeError("GitHub SSH authentication is not configured")
        if create_repository and (repository_url or not project_id or not project_name.strip()):
            raise ValueError("Invalid project repository bootstrap arguments")
        if not create_repository:
            repository_url = validate_repository_url(repository_url)

        workspace_root.mkdir(parents=True, exist_ok=True)
        with lock_path.open("w", encoding="utf-8") as lock_file:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(f"Workflow step {step_uuid} is already running") from exc

            report_event(
                step_id=str(step_uuid),
                event_type="dsh.started",
                message="DSH начал выполнение задачи.",
                event_id=f"{task_id}:started",
            )
            state = _read_state(state_file)
            if state["status"] != "new" and state.get("session_id") != session_id:
                raise RuntimeError("Recovery state references a different DSH session")
            has_saved_dsh_data = _has_saved_dsh_data(dsh_home)
            if state["status"] == "new" and has_saved_dsh_data:
                raise RuntimeError(
                    "DSH_HOME contains session data but the workspace recovery state is missing"
                )

            if create_repository:
                if state.get("repository_url"):
                    repository_url = validate_repository_url(state["repository_url"])
                    base_branch = state.get("default_branch") or base_branch
                    repository_html_url = state.get("repository_html_url", "")
                else:
                    created_repository = _create_github_repository(
                        project_id,
                        project_name,
                        project_description,
                    )
                    repository_url = validate_repository_url(created_repository["ssh_url"])
                    base_branch = created_repository["default_branch"]
                    repository_html_url = created_repository["html_url"]
                    state.update(
                        {
                            "status": "repository_created",
                            "session_id": session_id,
                            "repository_url": repository_url,
                            "repository_html_url": repository_html_url,
                            "default_branch": base_branch,
                        }
                    )
                    _write_state(state_file, state)
                report_event(
                    step_id=str(step_uuid),
                    event_type="repository.created",
                    message=(
                        "Project Manager создал приватный GitHub-репозиторий "
                        "и инициализировал его файлом README.md."
                    ),
                    event_id=f"{task_id}:repository-created",
                    payload={
                        "repository_url": repository_html_url,
                        "ssh_url": repository_url,
                        "default_branch": base_branch,
                    },
                )
            else:
                state.setdefault("repository_url", repository_url)
                state.setdefault("default_branch", base_branch)

            _prepare_repository(
                repository_url,
                base_branch,
                workspace,
                repository,
                branch_name,
            )
            dsh_home.mkdir(parents=True, exist_ok=True)

            if state["status"] in {"new", "repository_created"}:
                _write_state(
                    state_file,
                    {
                        "status": "running",
                        "session_id": session_id,
                        "repository_url": repository_url,
                        "repository_html_url": state.get("repository_html_url", ""),
                        "default_branch": base_branch,
                    },
                )
                final_response = _run_dsh(
                    dsh_home=dsh_home,
                    repository=repository,
                    session_id=session_id,
                    prompt=prompt,
                    resume=False,
                    model=model,
                    provider=provider,
                    base_url=base_url,
                    max_tokens=max_tokens,
                    reasoning_effort=reasoning_effort,
                )
                _write_state(
                    state_file,
                    {
                        "status": "completed",
                        "session_id": session_id,
                        "repository_url": repository_url,
                        "repository_html_url": state.get("repository_html_url", ""),
                        "default_branch": base_branch,
                        "final_response": final_response[:20000],
                    },
                )
            elif state["status"] == "running":
                final_response = _run_dsh(
                    dsh_home=dsh_home,
                    repository=repository,
                    session_id=session_id,
                    prompt=prompt,
                    resume=True,
                    model=model,
                    provider=provider,
                    base_url=base_url,
                    max_tokens=max_tokens,
                    reasoning_effort=reasoning_effort,
                )
                _write_state(
                    state_file,
                    {
                        "status": "completed",
                        "session_id": session_id,
                        "repository_url": repository_url,
                        "repository_html_url": state.get("repository_html_url", ""),
                        "default_branch": base_branch,
                        "final_response": final_response[:20000],
                    },
                )
            else:
                final_response = state.get("final_response", "")
                if not isinstance(final_response, str):
                    final_response = ""

            commit_sha = _commit_and_push(repository, branch_name, step_uuid)
            _write_state(
                state_file,
                {
                    "status": "pushed",
                    "session_id": session_id,
                    "repository_url": repository_url,
                    "repository_html_url": state.get("repository_html_url", ""),
                    "default_branch": base_branch,
                    "commit_sha": commit_sha,
                    "final_response": final_response[:20000],
                },
            )

        payload = {
            "session_id": session_id,
            "branch": branch_name,
            "commit_sha": commit_sha,
            "workspace": str(repository),
            "result": final_response[:20000],
        }
        report_event(
            step_id=str(step_uuid),
            event_type="dsh.completed",
            message="DSH завершил задачу." if not final_response else final_response[:500],
            event_id=f"{task_id}:completed",
            payload=payload,
        )
        return {
            "branch": branch_name,
            "commit_sha": commit_sha,
            "workspace": str(repository),
            "repository_url": repository_url,
            "default_branch": base_branch,
        }
    except SoftTimeLimitExceeded:
        report_event(
            step_id=str(step_uuid),
            event_type="dsh.failed",
            message=(
                "Этап превысил лимит времени; workspace и DSH-сессия сохранены для восстановления."
            ),
            event_id=f"{task_id}:failed",
        )
        raise
    except Exception as exc:
        report_event(
            step_id=str(step_uuid),
            event_type="dsh.failed",
            message=f"Ошибка DSH: {type(exc).__name__}: {exc}"[:500],
            event_id=f"{task_id}:failed",
        )
        raise
