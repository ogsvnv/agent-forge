"""Dispatch project work to AI employees through the isolated DSH worker."""

import logging
import re
from urllib.parse import urlsplit

from agents.models import AgentProfile
from django.db import IntegrityError, transaction
from django.utils import timezone
from projects.models import Project, ProjectStage

from workflows.client import enqueue_dsh_execution
from workflows.events import ACTIVE_STEP_STATUSES, record_workflow_event
from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep
from workflows.pipeline import PROJECT_PIPELINE

logger = logging.getLogger(__name__)
GITHUB_PATH = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GITHUB_SSH_SCP = re.compile(r"^git@github\.com:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?:\.git)?$")
GIT_BRANCH = re.compile(r"^[A-Za-z0-9._/-]+$")


def normalize_github_repository_url(repository_url: str) -> str:
    """Convert supported GitHub HTTPS or SSH URLs to the DSH worker's SSH format."""
    value = repository_url.strip()
    scp_match = GITHUB_SSH_SCP.fullmatch(value)
    if scp_match:
        return f"git@github.com:{scp_match.group(1)}.git"
    parsed = urlsplit(value)
    path = parsed.path.strip("/")
    repository_path = path.removesuffix(".git")
    if parsed.scheme == "ssh" and (
        parsed.username == "git"
        and parsed.hostname == "github.com"
        and parsed.port is None
        and not parsed.query
        and not parsed.fragment
        and GITHUB_PATH.fullmatch(repository_path)
    ):
        return f"git@github.com:{repository_path}.git"
    if parsed.scheme == "https" and (
        parsed.hostname == "github.com"
        and parsed.username is None
        and parsed.port is None
        and not parsed.query
        and not parsed.fragment
        and GITHUB_PATH.fullmatch(repository_path)
    ):
        return f"git@github.com:{repository_path}.git"
    raise ValueError(
        "Укажите GitHub URL в формате https://github.com/owner/repository "
        "или git@github.com:owner/repository.git."
    )


def validate_base_branch(branch: str) -> str:
    """Reject branch names that the isolated DSH worker cannot safely use."""
    value = branch.strip()
    if (
        not value
        or not GIT_BRANCH.fullmatch(value)
        or value.startswith(("-", "/"))
        or value.endswith(("/", "."))
        or ".." in value
        or "//" in value
    ):
        raise ValueError("Указана некорректная основная ветка Git.")
    return value


def _latest_branch(step: WorkflowStep, fallback: str) -> str:
    event = (
        step.events.filter(source=WorkflowEvent.Source.DSH, event_type="dsh.completed")
        .order_by("-created_at")
        .first()
    )
    if event and isinstance(event.payload, dict):
        branch = event.payload.get("branch")
        if isinstance(branch, str) and branch:
            return branch
    return fallback


def _build_prompt(run: WorkflowRun, spec, previous_steps: list[WorkflowStep]) -> str:
    project = run.project
    lines = [
        f"Проект: {project.name}",
        f"Описание: {project.description or 'Не указано.'}",
        (
            f"GitHub repository: {project.repository_url}"
            if project.repository_url
            else "GitHub repository: будет создан Project Manager на этом этапе"
        ),
        f"Основная ветка: {project.default_branch}",
        "",
        f"Твоя роль: {spec.agent_slug}.",
        f"Задача: {spec.title}.",
        f"Цель этапа: {spec.objective}",
    ]
    if previous_steps:
        lines.extend(["", "РЕЗУЛЬТАТЫ ПРЕДЫДУЩИХ СОТРУДНИКОВ:"])
        for previous in previous_steps:
            result = previous.result.strip() or previous.last_message
            if not result:
                result = "Текстовый отчёт не получен."
            lines.extend(
                [
                    f"\n### {previous.agent.name}: {previous.title}",
                    f"Ветка: {_latest_branch(previous, project.default_branch)}",
                    result[:10000],
                ]
            )
    lines.extend(
        [
            "",
            "ОБЯЗАТЕЛЬНЫЕ ПРАВИЛА:",
            "1. Перед работой прочитай AGENTS.md и относящиеся к задаче инструкции.",
            "2. Уважай архитектуру, стиль и обратную совместимость репозитория.",
            "3. Не раскрывай секреты, токены, приватные ключи и содержимое .env.",
            "4. Не изменяй основную ветку, не выполняй merge и не публикуй в production.",
            "5. Описывай только реально выполненные действия и результаты проверок.",
            "6. В конце дай краткий отчёт на русском языке.",
        ]
    )
    if spec.output_contract:
        lines.extend(["", "ФОРМАТ РЕЗУЛЬТАТА:", spec.output_contract])
    return "\n".join(lines)


def _mark_stages_started(project: Project, stage_numbers: tuple[int, ...], message: str) -> None:
    now = timezone.now()
    for stage in ProjectStage.objects.select_for_update().filter(
        project=project, number__in=stage_numbers
    ):
        if stage.status == ProjectStage.Status.COMPLETED:
            continue
        stage.status = ProjectStage.Status.IN_PROGRESS
        stage.last_message = message[:2000]
        if stage.started_at is None:
            stage.started_at = now
        stage.save(update_fields=("status", "last_message", "started_at", "updated_at"))


def _prepare_next_step(run_id: str) -> str | None:  # noqa: PLR0911, PLR0912, PLR0915
    """Create the next employee step if its employee is currently available."""
    try:
        with transaction.atomic():
            run = WorkflowRun.objects.select_for_update().select_related("project").get(pk=run_id)
            if run.status in (
                WorkflowRun.Status.SUCCEEDED,
                WorkflowRun.Status.FAILED,
                WorkflowRun.Status.CANCELLED,
            ):
                return None
            project = run.project
            if project is None:
                return None
            steps = list(run.steps.select_related("agent").order_by("sequence", "created_at"))
            if steps and steps[-1].status != WorkflowStep.Status.SUCCEEDED:
                return None
            completed_keys = {
                step.key for step in steps if step.status == WorkflowStep.Status.SUCCEEDED
            }
            spec = next((item for item in PROJECT_PIPELINE if item.key not in completed_keys), None)
            if spec is None:
                run.status = WorkflowRun.Status.SUCCEEDED
                run.save(update_fields=("status", "updated_at"))
                Project.objects.filter(pk=project.pk).update(
                    status=Project.Status.COMPLETED, updated_at=timezone.now()
                )
                return None
            if not project.repository_url and spec.key != "intake":
                if run.status != WorkflowRun.Status.WAITING:
                    run.status = WorkflowRun.Status.WAITING
                    run.save(update_fields=("status", "updated_at"))
                ProjectStage.objects.filter(
                    project=project, number__in=spec.stage_numbers
                ).update(
                    status=ProjectStage.Status.BLOCKED,
                    last_message="Ожидается GitHub-репозиторий для продолжения работы.",
                )
                return None
            if run.status == WorkflowRun.Status.WAITING and not steps:
                run.status = WorkflowRun.Status.QUEUED
                run.save(update_fields=("status", "updated_at"))
                ProjectStage.objects.filter(project=project, number=1).update(
                    status=ProjectStage.Status.PENDING, last_message=""
                )
            agent = AgentProfile.objects.filter(slug=spec.agent_slug, is_active=True).first()
            if agent is None:
                run.status = WorkflowRun.Status.FAILED
                run.save(update_fields=("status", "updated_at"))
                Project.objects.filter(pk=project.pk).update(
                    status=Project.Status.ON_HOLD, updated_at=timezone.now()
                )
                ProjectStage.objects.filter(project=project, number__in=spec.stage_numbers).update(
                    status=ProjectStage.Status.BLOCKED,
                    last_message=f"Сотрудник {spec.agent_slug} не найден или отключён.",
                )
                return None
            if WorkflowStep.objects.filter(agent=agent, status__in=ACTIVE_STEP_STATUSES).exists():
                return None
            try:
                if project.repository_url:
                    normalize_github_repository_url(project.repository_url)
                elif spec.key != "intake":
                    raise ValueError("Для продолжения workflow необходим GitHub repository.")
                base_branch = validate_base_branch(project.default_branch)
            except ValueError as error:
                run.status = WorkflowRun.Status.FAILED
                run.save(update_fields=("status", "updated_at"))
                Project.objects.filter(pk=project.pk).update(
                    status=Project.Status.ON_HOLD, updated_at=timezone.now()
                )
                ProjectStage.objects.filter(project=project, number__in=spec.stage_numbers).update(
                    status=ProjectStage.Status.BLOCKED, last_message=str(error)
                )
                return None
            previous_steps = [
                step for step in steps if step.status == WorkflowStep.Status.SUCCEEDED
            ]
            previous_branch = (
                _latest_branch(previous_steps[-1], base_branch) if previous_steps else base_branch
            )
            with transaction.atomic():
                step = WorkflowStep.objects.create(
                    run=run,
                    agent=agent,
                    key=spec.key,
                    title=spec.title,
                    sequence=spec.sequence,
                    prompt=_build_prompt(run, spec, previous_steps),
                    base_branch=previous_branch,
                )
            _mark_stages_started(
                project, spec.stage_numbers, f"{agent.name} получил задачу: {spec.title}."
            )
            Project.objects.filter(pk=project.pk).update(
                status=Project.Status.ACTIVE, updated_at=timezone.now()
            )
            run.status = WorkflowRun.Status.RUNNING
            run.save(update_fields=("status", "updated_at"))
            return str(step.pk)
    except IntegrityError:
        return None


def _dispatch_step(step_id: str) -> bool:
    try:
        with transaction.atomic():
            step = (
                WorkflowStep.objects.select_for_update()
                .select_related("agent", "run__project")
                .get(pk=step_id)
            )
            if step.status != WorkflowStep.Status.QUEUED or step.celery_task_id:
                return False
            project = step.run.project
            if project is None:
                return False

            create_repository = not bool(project.repository_url)
            if create_repository and step.key != "intake":
                raise ValueError("Only the Project Manager intake step may create a repository.")
            repository_url = (
                normalize_github_repository_url(project.repository_url)
                if project.repository_url
                else ""
            )
            record_workflow_event(
                step_id=step.pk,
                source=WorkflowEvent.Source.SYSTEM,
                event_type="step.assigned",
                message=(
                    f"{step.agent.name} получил задачу «{step.title}» по проекту «{project.name}»."
                ),
                external_id=f"step-assigned:{step.pk}",
            )
            task_id = enqueue_dsh_execution(
                step_id=str(step.pk),
                repository_url=repository_url,
                base_branch=step.base_branch,
                prompt=step.prompt,
                task_id=f"workflow-step-{step.pk}",
                create_repository=create_repository,
                project_id=str(project.pk),
                project_name=project.name,
                project_description=project.description,
            )
            WorkflowStep.objects.filter(pk=step.pk, celery_task_id="").update(
                celery_task_id=task_id,
                updated_at=timezone.now(),
            )
        return True
    except Exception as error:
        logger.exception("Unable to dispatch workflow step %s", step_id)
        try:
            record_workflow_event(
                step_id=step_id,
                source=WorkflowEvent.Source.SYSTEM,
                event_type="step.failed",
                message=(f"Не удалось передать задачу DSH Worker: {type(error).__name__}: {error}")[
                    :1000
                ],
                external_id=f"step-dispatch-failed:{step_id}",
            )
        except Exception:
            logger.exception("Unable to persist dispatch failure for workflow step %s", step_id)
        return False


def dispatch_ready_project_steps(limit: int = 100) -> int:
    """Dispatch queued steps and create the next step for projects ready to advance."""
    dispatched = 0
    pending_step_ids = list(
        WorkflowStep.objects.filter(
            run__project__isnull=False,
            status=WorkflowStep.Status.QUEUED,
            celery_task_id="",
        )
        .order_by("created_at")
        .values_list("pk", flat=True)[:limit]
    )
    for step_id in pending_step_ids:
        if _dispatch_step(str(step_id)):
            dispatched += 1
    run_ids = list(
        WorkflowRun.objects.filter(
            project__isnull=False,
            status__in=(
                WorkflowRun.Status.QUEUED,
                WorkflowRun.Status.RUNNING,
                WorkflowRun.Status.WAITING,
            ),
        )
        .order_by("created_at")
        .values_list("pk", flat=True)[:limit]
    )
    for run_id in run_ids:
        step_id = _prepare_next_step(str(run_id))
        if step_id and _dispatch_step(step_id):
            dispatched += 1
    return dispatched
