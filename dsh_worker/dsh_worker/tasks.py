"""Execute DSH requests and relay their results to Django."""

import contextlib
import fcntl
import hashlib
import itertools
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import uuid
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from celery.exceptions import SoftTimeLimitExceeded
from deepseek_harness import DeepSeekHarness

from dsh_worker.api import WorkerApiClient, WorkerApiError
from dsh_worker.celery import app
from dsh_worker.events import report_event, report_heartbeat, report_prompt
from dsh_worker.observability import format_sdk_notification

logger = logging.getLogger(__name__)
HEARTBEAT_INTERVAL_SECONDS = int(os.getenv("DSH_WORKER_HEARTBEAT_INTERVAL_SECONDS", "20"))
API_RETRY_DELAY_SECONDS = 5
API_MAX_RETRIES = 10
if HEARTBEAT_INTERVAL_SECONDS <= 0:
    raise RuntimeError("DSH_WORKER_HEARTBEAT_INTERVAL_SECONDS must be positive")


def _report_failure(  # noqa: PLR0913
    *,
    step_id: str,
    worker_id: str,
    task_id: str,
    attempt_id: str,
    message: str,
    task: Any,
    kind: str = "step",
) -> None:
    """Try to report a task failure without masking the original exception."""
    try:
        report_event(
            step_id=step_id,
            event_type="dsh.failed",
            message=message,
            event_id=f"{task_id}:{attempt_id}:failed",
            worker_id=worker_id,
            kind=kind,
        )
    except WorkerApiError as exc:
        if exc.status_code is None or exc.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise task.retry(
                exc=exc,
                countdown=API_RETRY_DELAY_SECONDS,
                max_retries=API_MAX_RETRIES,
            ) from exc
        if exc.code not in {"lease_lost", "step_terminal"}:
            logger.exception("Unable to report DSH failure for execution %s", step_id)
    except Exception:
        logger.exception("Unable to report DSH failure for execution %s", step_id)


def _heartbeat_loop(
    stop_event: threading.Event, step_id: str, worker_id: str, kind: str = "step"
) -> None:
    """Refresh the Django lease while the DSH SDK is executing."""
    while not stop_event.wait(HEARTBEAT_INTERVAL_SECONDS):
        try:
            report_heartbeat(step_id=step_id, worker_id=worker_id, kind=kind)
        except Exception:
            logger.exception("Unable to send DSH heartbeat for execution %s", step_id)


SOFT_TIME_LIMIT_SECONDS = int(os.getenv("DSH_TASK_SOFT_TIME_LIMIT_SECONDS", "3600"))
if SOFT_TIME_LIMIT_SECONDS <= 0:
    raise RuntimeError("DSH_TASK_SOFT_TIME_LIMIT_SECONDS must be positive")
HARD_TIME_LIMIT_SECONDS = SOFT_TIME_LIMIT_SECONDS + 60
SUPPORTED_DSH_PERMISSION_MODES = frozenset({"read-only", "workspace-write", "danger-full-access"})
EXECUTION_STATUSES = frozenset({"running", "completed"})

DSH_MESSAGES_PROTOCOL = "messages"
DSH_OPENAI_COMPAT_PROTOCOL = "openai-completions"
SUPPORTED_DSH_API_PROTOCOLS = frozenset({DSH_MESSAGES_PROTOCOL, DSH_OPENAI_COMPAT_PROTOCOL})
OPENAI_COMPAT_PLUGIN = "@deepseek-ai/dsh-llm-pi-ai@0.3.0-rc.2"
OPENAI_COMPAT_MAX_TOKENS_FIELDS = frozenset({"max_tokens", "max_completion_tokens"})
DSH_RESUME_PROMPT = (
    "Continue the original task from the saved session. Inspect the workspace "
    "and complete only the remaining work. Do not repeat completed actions."
)


def _get_dsh_max_tokens() -> int:
    """Return the default DSH max_tokens, capped below the inference context."""
    raw = os.getenv("DSH_MAX_TOKENS", "65536")
    try:
        value = int(raw)
    except ValueError:
        logger.warning("Invalid DSH_MAX_TOKENS=%r, using 65536", raw)
        return 65536
    if value <= 0:
        logger.warning("Invalid DSH_MAX_TOKENS=%r, using 65536", raw)
        return 65536
    return value


def _get_dsh_permission_mode() -> str:
    """Return and export the configured permission preset for the DSH runtime."""
    permission_mode = os.getenv("DSH_PERMISSION_MODE", "danger-full-access").strip()
    if permission_mode not in SUPPORTED_DSH_PERMISSION_MODES:
        supported_modes = ", ".join(sorted(SUPPORTED_DSH_PERMISSION_MODES))
        raise RuntimeError(f"DSH_PERMISSION_MODE must be one of: {supported_modes}")
    os.environ["DSH_PERMISSION_MODE"] = permission_mode
    return permission_mode


def _read_state(state_file: Path) -> dict[str, Any]:
    if not state_file.exists():
        return {"status": "new"}
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read workflow recovery state: {state_file}") from exc
    if not isinstance(state, dict) or state.get("status") not in EXECUTION_STATUSES:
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


def _has_saved_data(path: Path) -> bool:
    """Return whether a path contains data that must not be overwritten."""
    return path.exists() and any(path.iterdir())


def _ensure_openai_compat_plugin(dsh_home: Path, profile: str) -> None:
    """Install the pinned pi-ai adapter into this isolated DSH profile once."""
    marker = dsh_home / ".agent-forge-pi-ai-plugin"
    marker_content = f"{profile}\n{OPENAI_COMPAT_PLUGIN}\n"
    if marker.exists() and marker.read_text(encoding="utf-8") == marker_content:
        return

    environment = os.environ.copy()
    environment["DSH_HOME"] = str(dsh_home)
    # The DSH profile is itself a pnpm workspace root, and pnpm refuses to
    # add dependencies to the workspace root without this setting.
    subprocess.run(
        ["pnpm", "config", "set", "ignore-workspace-root-check", "true", "--location", "global"],
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    try:
        subprocess.run(
            ["dsh", "plugin", "--profile", profile, "add", OPENAI_COMPAT_PLUGIN],
            cwd=dsh_home,
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(
            "Unable to install the OpenAI-compatible DSH adapter; "
            "check npm access and the dsh-worker Node.js/pnpm installation"
        ) from exc

    marker.write_text(marker_content, encoding="utf-8")


def _optional_positive_int(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be a positive integer")
    return value


def _yaml_quote(value: str) -> str:
    """Quote a YAML string without relying on YAML-specific escaping rules."""
    return json.dumps(value, ensure_ascii=False)


def _prepare_openai_compat_patch(
    dsh_home: Path,
    profile: str,
    harness_options: dict[str, Any],
    base_url: str | None,
) -> Path:
    """Build an invocation patch for an OpenAI Chat Completions provider."""
    effective_base_url = base_url or os.getenv("DSH_PROVIDER_BASE_URL", "").strip()
    parsed_url = urlsplit(effective_base_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise RuntimeError(
            "DSH_PROVIDER_BASE_URL must be an absolute http(s) URL for openai-completions"
        )

    provider_id = str(harness_options["provider"])
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", provider_id):
        raise RuntimeError("OpenAI-compatible provider ID must use lowercase letters and hyphens")

    api_key_env = "OPENAI_COMPAT_API_KEY" if os.getenv("OPENAI_COMPAT_API_KEY", "").strip() else ""

    max_tokens_field = os.getenv("DSH_OPENAI_COMPAT_MAX_TOKENS_FIELD", "max_tokens").strip()
    if max_tokens_field not in OPENAI_COMPAT_MAX_TOKENS_FIELDS:
        supported = ", ".join(sorted(OPENAI_COMPAT_MAX_TOKENS_FIELDS))
        raise RuntimeError(f"DSH_OPENAI_COMPAT_MAX_TOKENS_FIELD must be one of: {supported}")

    model_config: dict[str, Any] = {
        "id": str(harness_options["model"]),
        "maxTokens": int(harness_options["max_tokens"]),
    }
    context_window = _optional_positive_int("DSH_MODEL_CONTEXT_WINDOW")
    if context_window is not None:
        model_config["contextWindow"] = context_window

    dsh_home.mkdir(parents=True, exist_ok=True)
    _ensure_openai_compat_plugin(dsh_home, profile)
    lines = [
        "- insert:",
        "    - id: agent-forge-openai-compatible-provider",
        "      name: '@deepseek-ai/dsh-llm-pi-ai/provider'",
        "      config:",
        f"        provider: {_yaml_quote(provider_id)}",
        "        displayName: 'OpenAI Compatible'",
        f"        api: {_yaml_quote(DSH_OPENAI_COMPAT_PROTOCOL)}",
        f"        baseURL: {_yaml_quote(effective_base_url)}",
    ]
    if api_key_env:
        lines.append(f"        apiKeyEnv: {_yaml_quote(api_key_env)}")
    lines.extend(
        [
            "        compat:",
            f"          maxTokensField: {_yaml_quote(max_tokens_field)}",
            "        models:",
            f"          - id: {_yaml_quote(model_config['id'])}",
            f"            maxTokens: {model_config['maxTokens']}",
        ]
    )
    if context_window is not None:
        lines.append(f"            contextWindow: {context_window}")

    patch_path = dsh_home / ".agent-forge-openai-provider.patch.yml"
    patch_content = "\n".join(lines) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=dsh_home,
        prefix=".openai-provider.",
        delete=False,
    ) as temporary_file:
        temporary_file.write(patch_content)
        temporary_file.flush()
        os.fsync(temporary_file.fileno())
        temporary_path = Path(temporary_file.name)
    os.replace(temporary_path, patch_path)
    return patch_path


def _build_dsh_harness_options(  # noqa: PLR0913
    *,
    dsh_home: Path,
    workspace: Path,
    model: str | None,
    provider: str | None,
    base_url: str | None,
    max_tokens: int | None,
    reasoning_effort: str | None,
) -> dict[str, Any]:
    profile = os.getenv("DSH_PROFILE", "sdk")
    api_protocol = os.getenv("DSH_API_PROTOCOL", DSH_MESSAGES_PROTOCOL).strip().lower()
    if api_protocol not in SUPPORTED_DSH_API_PROTOCOLS:
        supported = ", ".join(sorted(SUPPORTED_DSH_API_PROTOCOLS))
        raise RuntimeError(f"DSH_API_PROTOCOL must be one of: {supported}")

    effective_model = model or os.getenv("DSH_MODEL", "deepseek-v4-flash")
    if max_tokens is None:
        max_tokens = _get_dsh_max_tokens()
    effective_provider = provider or (
        os.getenv("DSH_OPENAI_COMPAT_PROVIDER", "openai-compatible")
        if api_protocol == DSH_OPENAI_COMPAT_PROTOCOL
        else os.getenv("DSH_PROVIDER", "deepseek-official")
    )
    harness_options: dict[str, Any] = {
        "provider": effective_provider,
        "model": effective_model,
        "cwd": str(workspace),
        "dsh_home": str(dsh_home),
        "profile": profile,
        "max_tokens": max_tokens,
    }

    if api_protocol == DSH_OPENAI_COMPAT_PROTOCOL:
        patch_path = _prepare_openai_compat_patch(
            dsh_home,
            profile,
            harness_options,
            base_url,
        )
        harness_options["patches"] = (str(patch_path),)
    else:
        effective_base_url = base_url or os.getenv("DEEPSEEK_BASE_URL")
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if effective_base_url:
            harness_options["base_url"] = effective_base_url
        if api_key:
            harness_options["api_key"] = api_key
    if reasoning_effort:
        harness_options["reasoning_effort"] = reasoning_effort

    return harness_options


def _ensure_github_known_hosts() -> Path | None:
    """Cache GitHub's host key once per container for StrictHostKeyChecking."""
    known_hosts = Path("/tmp/ssh/known_hosts")
    if known_hosts.exists():
        return known_hosts
    try:
        known_hosts.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with known_hosts.open("w", encoding="utf-8") as host_file:
            subprocess.run(
                ["ssh-keyscan", "-t", "ed25519", "github.com"],
                check=True,
                stdout=host_file,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        known_hosts.chmod(0o600)
        return known_hosts
    except (OSError, subprocess.SubprocessError):
        logger.warning("Unable to fetch GitHub host key; using accept-new host checking")
        return None


def _prepare_dsh_home_credentials(dsh_home: Path, *, token: str, private_key: str) -> list[Path]:
    """Write credentials under ``$DSH_HOME`` and return dirs to clean up."""
    if not token and not private_key:
        return []
    _write_dsh_home_credentials(dsh_home, token=token, private_key=private_key)
    return [dsh_home / ".gh-config", dsh_home / ".ssh"]


def _write_dsh_home_credentials(dsh_home: Path, *, token: str, private_key: str) -> None:
    """Write GitHub credentials as 0600 files under ``$DSH_HOME`` for the agent.

    DSH sanitizes the environment passed to the agent shell, so the exported
    ``GH_TOKEN``/``GIT_SSH_COMMAND`` variables are invisible there. The files
    below let the agent authenticate ``gh`` via ``GH_CONFIG_DIR`` and git via
    an explicit ``ssh -i`` command. Callers remove them when the execution
    ends; they are never written into the workspace.
    """
    if token:
        config_dir = dsh_home / ".gh-config"
        config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        hosts_file = config_dir / "hosts.yml"
        hosts_file.write_text(
            "github.com:\n"
            "    user: agent-forge\n"
            f"    oauth_token: {token}\n"
            "    git_protocol: https\n",
            encoding="utf-8",
        )
        os.chmod(hosts_file, 0o600)
    if private_key:
        ssh_dir = dsh_home / ".ssh"
        ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        key_file = ssh_dir / "id"
        key_file.write_text(private_key + "\n", encoding="utf-8")
        os.chmod(key_file, 0o600)


def _fetch_github_credentials(project_id: str) -> tuple[str, str]:
    """Return ``(private_key, token)`` for a project; empty on any failure."""
    try:
        credentials = WorkerApiClient().github_credentials(project_id)
    except Exception:  # noqa: BLE001 - credentials are best-effort
        logger.exception("Unable to fetch GitHub credentials for project %s", project_id)
        return "", ""
    return (
        credentials.get("github_ssh_private_key", "").strip(),
        credentials.get("github_token", "").strip(),
    )


@contextlib.contextmanager
def _github_credentials(
    project_id: str | None, execution_uuid: uuid.UUID, dsh_home: Path | None = None
):
    """Scope a project's GitHub credentials to one DSH execution.

    The SSH private key is written to an ephemeral 0600 file referenced by
    GIT_SSH_COMMAND and GITHUB_TOKEN/GH_TOKEN are exported. Previous
    environment values are restored and the key material is removed when the
    execution ends, so credentials never leak between projects.

    The DSH shell runs with a sanitized environment allowlist, so exported
    variables never reach the agent. When ``dsh_home`` is given, the same
    material is therefore also written as 0600 files under ``$DSH_HOME``
    (``.gh-config/hosts.yml`` for ``gh`` and ``.ssh/id`` for git over SSH)
    and removed afterwards; the prompt tells the agent how to use them.
    """
    saved: dict[str, str | None] = {}
    key_dir: Path | None = None
    dsh_credential_dirs: list[Path] = []

    def _set_env(name: str, value: str) -> None:
        if name not in saved:
            saved[name] = os.environ.get(name)
        os.environ[name] = value

    try:
        if project_id:
            private_key, token = _fetch_github_credentials(project_id)
            if private_key:
                key_dir = Path(tempfile.mkdtemp(prefix=f"af-github-{execution_uuid}-"))
                key_file = key_dir / "id"
                key_file.write_text(private_key + "\n", encoding="utf-8")
                os.chmod(key_file, 0o600)
                known_hosts = _ensure_github_known_hosts()
                if known_hosts is not None:
                    _set_env(
                        "GIT_SSH_COMMAND",
                        f"ssh -i {key_file} -o UserKnownHostsFile={known_hosts} "
                        "-o StrictHostKeyChecking=yes",
                    )
                else:
                    _set_env(
                        "GIT_SSH_COMMAND",
                        f"ssh -i {key_file} -o StrictHostKeyChecking=accept-new",
                    )
            if token:
                _set_env("GITHUB_TOKEN", token)
                _set_env("GH_TOKEN", token)
            if dsh_home is not None:
                dsh_credential_dirs = _prepare_dsh_home_credentials(
                    dsh_home, token=token, private_key=private_key
                )
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        if key_dir is not None:
            shutil.rmtree(key_dir, ignore_errors=True)
        for credential_dir in dsh_credential_dirs:
            shutil.rmtree(credential_dir, ignore_errors=True)


def _run_dsh(  # noqa: PLR0913
    *,
    dsh_home: Path,
    workspace: Path,
    session_id: str,
    prompt: str,
    resume: bool,
    model: str | None,
    provider: str | None,
    base_url: str | None,
    max_tokens: int | None,
    reasoning_effort: str | None,
    prompt_logger: Callable[[str, str], None] | None = None,
    notification_handler: Callable[[Any], None] | None = None,
) -> str:
    harness_options = _build_dsh_harness_options(
        dsh_home=dsh_home,
        workspace=workspace,
        model=model,
        provider=provider,
        base_url=base_url,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
    )
    permission_mode = _get_dsh_permission_mode()
    with DeepSeekHarness(**harness_options) as harness:
        if resume:
            try:
                session = harness.resume_session(
                    session_id,
                    {"permission_mode": permission_mode},
                )
            except Exception as exc:  # noqa: BLE001 - fall back to a fresh run
                if "not found" not in str(exc).lower():
                    raise
                logger.warning(
                    "DSH session %s not found for resume, starting a fresh run", session_id
                )
                if prompt_logger is not None:
                    prompt_logger(prompt, "task")
                run_options = {"session_id": session_id}
                if notification_handler is not None:
                    run_options["on_notification"] = notification_handler
                result = harness.run(prompt, **run_options)
            else:
                if prompt_logger is not None:
                    prompt_logger(DSH_RESUME_PROMPT, "resume")
                run_options = (
                    {"on_notification": notification_handler}
                    if notification_handler is not None
                    else {}
                )
                result = session.run(DSH_RESUME_PROMPT, **run_options)
        else:
            if prompt_logger is not None:
                prompt_logger(prompt, "task")
            run_options = {"session_id": session_id}
            if notification_handler is not None:
                run_options["on_notification"] = notification_handler
            result = harness.run(prompt, **run_options)

    if result.finish_reason != "completed":
        reason = result.finish_reason or "missing finish reason"
        diagnostic = (result.final_response or "").strip()[:500]
        detail = f": {diagnostic}" if diagnostic else ""
        raise RuntimeError(f"DSH did not complete the task (finish_reason={reason}){detail}")
    return result.final_response or ""


def _execute_workflow_execution(  # noqa: PLR0912, PLR0913, PLR0915
    task: Any,
    kind: str,
    *,
    execution_id: str,
    prompt: str,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    project_id: str | None = None,
) -> dict[str, str]:
    """Run DSH in a workspace isolated to this DSH session."""
    execution_uuid = uuid.UUID(execution_id)
    project_uuid = uuid.UUID(project_id) if project_id else None
    task_id = str(task.request.id or uuid.uuid4())
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{task_id}"[:120]
    # Unique per attempt: task_id is deterministic per execution and the pid
    # can repeat after a container restart, so without this the backend
    # idempotency check would swallow dsh.started and never grant the lease.
    attempt_id = uuid.uuid4().hex[:12]
    heartbeat_stop = threading.Event()
    heartbeat_thread = None
    workspace_root = Path(os.getenv("DSH_WORKSPACES_DIR", "/workspaces"))
    state_file = workspace_root / ".state" / f"{execution_uuid}.json"
    dsh_home = Path(os.getenv("DSH_HOME", "/dsh-home")) / str(execution_uuid)
    session_id = f"workflow-{kind}-{execution_uuid}"
    session_workspace = workspace_root / "sessions" / str(execution_uuid)
    legacy_workspace = (
        workspace_root / "projects" / str(project_uuid)
        if project_uuid
        else workspace_root / str(execution_uuid)
    )
    # Resume in-flight sessions created before workspaces became session-scoped.
    preserve_legacy_workspace = (
        state_file.exists() and legacy_workspace.is_dir() and not session_workspace.exists()
    )
    workspace = legacy_workspace if preserve_legacy_workspace else session_workspace
    lock_path = (
        workspace_root / f".project-{project_uuid}.lock"
        if preserve_legacy_workspace and project_uuid
        else workspace_root / f".{execution_uuid}.lock"
    )

    try:
        if not prompt.strip():
            raise ValueError("prompt must not be empty")

        workspace_root.mkdir(parents=True, exist_ok=True)
        workspace.mkdir(parents=True, exist_ok=True)
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        state_file.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("w", encoding="utf-8") as lock_file:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(f"Workflow {kind} {execution_uuid} is already running") from exc

            report_event(
                step_id=str(execution_uuid),
                event_type="dsh.started",
                message="DSH начал выполнение задачи.",
                event_id=f"{task_id}:{attempt_id}:started",
                worker_id=worker_id,
                payload={"session_id": session_id},
                kind=kind,
            )
            heartbeat_thread = threading.Thread(
                target=_heartbeat_loop,
                args=(heartbeat_stop, str(execution_uuid), worker_id, kind),
                daemon=True,
            )
            heartbeat_thread.start()
            state = _read_state(state_file)
            if state.get("session_id") not in (None, session_id):
                raise RuntimeError("Recovery state references a different DSH session")
            if state["status"] == "new":
                if _has_saved_data(workspace):
                    raise RuntimeError(
                        "Session workspace contains data but its recovery state is missing"
                    )
                if _has_saved_data(dsh_home):
                    raise RuntimeError(
                        "DSH_HOME contains session data but the workspace recovery state is missing"
                    )

            dsh_home.mkdir(parents=True, exist_ok=True)
            if state["status"] == "completed":
                final_response = str(state.get("final_response", ""))
            else:
                _write_state(
                    state_file,
                    {"status": "running", "session_id": session_id},
                )

                def log_prompt(actual_prompt: str, prompt_type: str) -> None:
                    try:
                        report_prompt(
                            step_id=str(execution_uuid),
                            worker_id=worker_id,
                            session_id=session_id,
                            attempt_id=attempt_id,
                            prompt_type=prompt_type,
                            prompt=actual_prompt,
                        )
                    except Exception:  # noqa: BLE001 - prompt logging is best-effort
                        logger.warning(
                            "Failed to persist DSH prompt for %s", execution_uuid, exc_info=True
                        )

                sdk_tool_names: dict[str, str] = {}
                sdk_event_counter = itertools.count()
                observation_enabled = True

                def observe_dsh_notification(notification: Any) -> None:
                    nonlocal observation_enabled
                    if not observation_enabled:
                        return
                    try:
                        observed = format_sdk_notification(notification, sdk_tool_names)
                        if observed is None:
                            return
                        event = getattr(notification, "payload", {}).get("event", {})
                        sequence = event.get("seq") if isinstance(event, dict) else None
                        if not isinstance(sequence, (str, int)) or isinstance(sequence, bool):
                            sequence = next(sdk_event_counter)
                        session_id_value = getattr(notification, "payload", {}).get("sessionId", "")
                        fingerprint = hashlib.sha256(
                            f"{session_id_value}:{sequence}".encode()
                        ).hexdigest()[:20]
                        message = observed["message"]
                        logger.info("DSH activity: %s", message)
                        report_event(
                            step_id=str(execution_uuid),
                            worker_id=worker_id,
                            event_type=observed["event_type"],
                            message=message,
                            event_id=f"{task_id}:{attempt_id}:sdk:{fingerprint}",
                            payload=observed["payload"],
                            kind=kind,
                        )
                    except WorkerApiError as exc:
                        if exc.code in {"lease_lost", "step_terminal"}:
                            observation_enabled = False
                            logger.warning(
                                "Stopping DSH event forwarding for %s: %s",
                                execution_uuid,
                                exc.code,
                            )
                        else:
                            logger.exception(
                                "Unable to forward DSH activity for %s", execution_uuid
                            )
                    except Exception:
                        logger.exception(
                            "Unable to process DSH activity notification for %s", execution_uuid
                        )

                with _github_credentials(project_id, execution_uuid, dsh_home=dsh_home):
                    final_response = _run_dsh(
                        dsh_home=dsh_home,
                        workspace=workspace,
                        session_id=session_id,
                        prompt=prompt,
                        resume=state["status"] == "running",
                        model=model,
                        provider=provider,
                        base_url=base_url,
                        max_tokens=max_tokens,
                        reasoning_effort=reasoning_effort,
                        prompt_logger=log_prompt,
                        notification_handler=observe_dsh_notification,
                    )
                _write_state(
                    state_file,
                    {
                        "status": "completed",
                        "session_id": session_id,
                        "final_response": final_response[:20000],
                    },
                )

        payload = {
            "session_id": session_id,
            "workspace": str(workspace),
            "result": final_response[:20000],
        }
        report_event(
            step_id=str(execution_uuid),
            event_type="dsh.completed",
            message=final_response[:500] or "DSH завершил задачу.",
            event_id=f"{task_id}:{attempt_id}:completed",
            worker_id=worker_id,
            payload=payload,
            kind=kind,
        )
        return payload
    except WorkerApiError as exc:
        if exc.code == "lease_lost":
            logger.info("DSH worker lost ownership of execution %s", execution_uuid)
            return {"status": "lease_lost"}
        if exc.code == "step_terminal":
            logger.info("DSH execution %s is already terminal", execution_uuid)
            return {"status": "already_terminal"}
        if exc.status_code is None or exc.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
            raise task.retry(
                exc=exc,
                countdown=API_RETRY_DELAY_SECONDS,
                max_retries=API_MAX_RETRIES,
            ) from exc
        raise
    except SoftTimeLimitExceeded:
        _report_failure(
            step_id=str(execution_uuid),
            worker_id=worker_id,
            task_id=task_id,
            attempt_id=attempt_id,
            message="Этап превысил лимит времени; workspace и DSH-сессия сохранены "
            "для восстановления.",
            task=task,
            kind=kind,
        )
        raise
    except Exception as exc:
        _report_failure(
            step_id=str(execution_uuid),
            worker_id=worker_id,
            task_id=task_id,
            attempt_id=attempt_id,
            message=f"Ошибка DSH: {type(exc).__name__}: {exc}"[:500],
            task=task,
            kind=kind,
        )
        raise
    finally:
        heartbeat_stop.set()
        if heartbeat_thread is not None:
            heartbeat_thread.join(timeout=1)


@app.task(
    bind=True,
    name="dsh_worker.tasks.execute_workflow_step",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=SOFT_TIME_LIMIT_SECONDS,
    time_limit=HARD_TIME_LIMIT_SECONDS,
)
def execute_workflow_step(  # noqa: PLR0913
    self: Any,
    *,
    step_id: str,
    prompt: str,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    project_id: str | None = None,
) -> dict[str, str]:
    """Run DSH for one legacy workflow step."""
    return _execute_workflow_execution(
        self,
        "step",
        execution_id=step_id,
        prompt=prompt,
        model=model,
        provider=provider,
        base_url=base_url,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        project_id=project_id,
    )


@app.task(
    bind=True,
    name="dsh_worker.tasks.execute_workflow_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=SOFT_TIME_LIMIT_SECONDS,
    time_limit=HARD_TIME_LIMIT_SECONDS,
)
def execute_workflow_task(  # noqa: PLR0913
    self: Any,
    *,
    task_id: str,
    prompt: str,
    model: str | None = None,
    provider: str | None = None,
    base_url: str | None = None,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
    project_id: str | None = None,
) -> dict[str, str]:
    """Run DSH for one workflow task."""
    return _execute_workflow_execution(
        self,
        "task",
        execution_id=task_id,
        prompt=prompt,
        model=model,
        provider=provider,
        base_url=base_url,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        project_id=project_id,
    )


def _remove_workspace_path(path: Path, expected_parent: Path) -> None:
    """Remove a single workspace-owned path without following symlinks."""
    if path.parent.resolve() != expected_parent.resolve():
        raise ValueError(f"Refusing to remove path outside workspace root: {path}")
    if path.is_symlink():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


@app.task(name="dsh_worker.tasks.cleanup_workspaces")
def cleanup_workspaces() -> int:
    """Remove only workspaces Django confirms are old and terminal."""
    client = WorkerApiClient()
    step_ids, task_ids = client.cleanup_candidates()
    workspace_root = Path(os.getenv("DSH_WORKSPACES_DIR", "/workspaces"))
    dsh_home_root = Path(os.getenv("DSH_HOME", "/dsh-home"))
    state_root = workspace_root / ".state"
    workspace_root.mkdir(parents=True, exist_ok=True)

    removed_step_ids = []
    removed_task_ids = []
    for step_id in [*step_ids, *task_ids]:
        try:
            step_uuid = uuid.UUID(step_id)
        except (ValueError, TypeError, AttributeError):
            logger.warning("Ignoring invalid workspace cleanup ID: %r", step_id)
            continue

        workspace = workspace_root / "sessions" / str(step_uuid)
        legacy_task_workspace = workspace_root / str(step_uuid)
        dsh_home = dsh_home_root / str(step_uuid)
        state_file = state_root / f"{step_uuid}.json"
        lock_path = workspace_root / f".{step_uuid}.lock"

        try:
            with lock_path.open("a", encoding="utf-8") as lock_file:
                try:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    logger.info("Skipping locked DSH workspace %s", step_uuid)
                    continue

                _remove_workspace_path(workspace, workspace_root / "sessions")
                _remove_workspace_path(legacy_task_workspace, workspace_root)
                _remove_workspace_path(dsh_home, dsh_home_root)
                _remove_workspace_path(state_file, state_root)
                if str(step_uuid) in task_ids:
                    removed_task_ids.append(str(step_uuid))
                else:
                    removed_step_ids.append(str(step_uuid))
        except OSError:
            logger.exception("Unable to clean DSH workspace %s", step_uuid)

    if removed_step_ids or removed_task_ids:
        client.acknowledge_workspace_cleanup(removed_step_ids, removed_task_ids)

    logger.info(
        "Removed %s expired DSH workspaces",
        len(removed_step_ids) + len(removed_task_ids),
    )
    return len(removed_step_ids) + len(removed_task_ids)
