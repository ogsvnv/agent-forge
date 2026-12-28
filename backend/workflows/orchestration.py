"""Dispatch project work to AI employees through the isolated DSH worker."""

import logging
import re
from urllib.parse import urlsplit

from agents.models import AgentPosition, AgentProfile
from django.db import IntegrityError, transaction
from django.utils import timezone
from projects.models import Project, ProjectStage

from workflows.client import enqueue_dsh_execution
from workflows.events import ACTIVE_STEP_STATUSES, record_workflow_event
from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep
from workflows.pipeline import PROJECT_PIPELINE, PROJECT_PIPELINE_BY_KEY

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
    """Return the branch reported by the DSH employee, if available."""
    event = (
        step.events.filter(source=WorkflowEvent.Source.DSH, event_type="dsh.completed")
        .order_by("-created_at")
        .first()
    )
    if event and isinstance(event.payload, dict):
        branch = event.payload.get("branch")
        if not isinstance(branch, str):
            metadata = event.payload.get("agent_result")
            branch = metadata.get("branch") if isinstance(metadata, dict) else None
        if isinstance(branch, str) and branch:
            return branch
    return fallback


def _build_prompt(  # noqa: PLR0913, PLR0917
    run: WorkflowRun,
    spec,
    previous_steps: list[WorkflowStep],
    base_branch: str,
    step_id: str,
    agent: AgentProfile,
) -> str:
    project = run.project
    lines = [
        f"Проект: {project.name}",
        f"Описание: {project.description or 'Не указано.'}",
        (
            f"GitHub repository: {project.repository_url}"
            if project.repository_url
            else "GitHub repository: пока не создан"
        ),
        f"Ветка-основа: {base_branch}",
        f"ID задания Agent Forge: {step_id}",
        "",
        f"Твоя роль: {spec.agent_slug}.",
        f"Задача: {spec.title}.",
        f"Цель этапа: {spec.objective}",
    ]
    if agent.instructions.strip():
        lines.extend(
            [
                "",
                f"ПЕРСОНАЛЬНАЯ ИНСТРУКЦИЯ СОТРУДНИКА — {agent.name} (формат AGENTS.md):",
                agent.instructions.strip(),
                "Конкретное задание Agent Forge имеет приоритет, если отдельное требование "
                "инструкции противоречит ему.",
            ]
        )
    if previous_steps:
        lines.extend(["", "РЕЗУЛЬТАТЫ ПРЕДЫДУЩИХ СОТРУДНИКОВ:"])
        for previous in previous_steps:
            result = previous.result.strip() or previous.last_message
            if not result:
                result = "Текстовый отчёт не получен."
            lines.extend(
                [
                    f"\n### {previous.agent.name}: {previous.title}",
                    f"Рабочая ветка: {_latest_branch(previous, project.default_branch)}",
                    result[:10000],
                ]
            )

    lines.extend(
        [
            "",
            "ПРАВИЛА:",
            "1. Выполняй поручение самостоятельно средствами DSH и его инструментов.",
            "2. Agent Forge и DSH Worker только передают задание и принимают результат. "
            "Они не выполняют Git/GitHub-команды, не клонируют репозиторий и не создают commits.",
            "3. Не раскрывай секреты, токены, приватные ключи и содержимое .env.",
            "4. Не сообщай о выполнении действий, которые фактически не выполнены.",
            "5. В конце дай краткий отчёт на русском языке.",
            "",
            "РАБОТА С GITHUB И GIT:",
            (
                "6. Репозиторий ещё не создан. Ты Project Manager. В текущей пустой рабочей "
                "директории создай README.md, затем выполни git init -b main, настрой локальные "
                "git user.name и user.email, создай первый commit. После этого создай приватный "
                "репозиторий через GitHub CLI: gh repo create <repo-name> --private --source=. "
                "--remote=origin --push. Для авторизации используй уже доступный в окружении "
                "GITHUB_TOKEN. Не печатай токен. Получи фактический URL репозитория "
                "и default branch."
                if not project.repository_url and spec.key == "intake"
                else (
                    f"6. Клонируй {project.repository_url or 'указанный GitHub repository'} "
                    f"в текущую пустую рабочую директорию из ветки {base_branch}."
                    if project.repository_url
                    else "6. Репозиторий не указан. Не выдумывай URL; сообщи о блокере."
                )
            ),
            (
                f"7. Создай рабочую ветку agent-forge/workflow-{step_id}. "
                "Выполни постановку Project Manager, оформи README как паспорт проекта, "
                "создай commit и отправь рабочую ветку в GitHub. Не изменяй основную ветку."
                if spec.key == "intake"
                else (
                    f"7. Создай рабочую ветку agent-forge/workflow-{step_id}. "
                    "Реализуй согласованный план, запусти проверки, создай commit и отправь "
                    "рабочую ветку в GitHub. Не изменяй основную ветку."
                    if spec.key == "implementation"
                    else "7. Работай с репозиторием только для чтения. Верни анализ, план, ревью, "
                    "результат QA или итоговый отчёт согласно своей роли. Не создавай commits."
                )
            ),
            "8. Если выполнял Git-команды, проверь фактическую ветку и commit SHA. "
            "Для read-only роли укажи ветку-основу и текущий commit SHA.",
            "",
            "ФОРМАТ МАШИННОГО РЕЗУЛЬТАТА:",
            "В конце ответа добавь одну строку с JSON-комментарием:",
            '<!-- AGENT_FORGE_RESULT: {"repository_url": null, "default_branch": null, '
            '"branch": null, "commit_sha": null} -->',
            "Укажи фактические значения repository_url, default_branch, branch и commit_sha. "
            "Если значение неизвестно, используй null. Не включай секреты.",
        ]
    )
    return "\n".join(lines)


def _available_agent_for_position(spec):
    """Find an available hired employee assigned to a pipeline position."""
    position = (
        AgentPosition.objects.select_for_update().filter(workflow_key=spec.agent_slug).first()
    )
    if position is None:
        return None, f"Должность для этапа «{spec.title}» отсутствует в справочнике."

    candidates = list(
        AgentProfile.objects.select_for_update()
        .filter(position=position, is_hired=True, is_active=True)
        .order_by("sort_order", "name")
    )
    if not candidates:
        return None, f"Не нанят сотрудник на должность «{position.name}»."

    for candidate in candidates:
        if candidate.is_on_vacation:
            continue
        if not WorkflowStep.objects.filter(
            agent=candidate,
            status__in=ACTIVE_STEP_STATUSES,
        ).exists():
            return candidate, None

    if all(candidate.is_on_vacation for candidate in candidates):
        return None, f"Все сотрудники на должности «{position.name}» находятся в отпуске."
    return None, None


def _block_project_stage(
    run: WorkflowRun,
    project: Project,
    stage_numbers: tuple[int, ...],
    message: str,
) -> None:
    run.status = WorkflowRun.Status.WAITING
    run.save(update_fields=("status", "updated_at"))
    ProjectStage.objects.filter(project=project, number__in=stage_numbers).update(
        status=ProjectStage.Status.BLOCKED,
        last_message=message[:2000],
    )


def _mark_stages_started(
    project: Project,
    stage_numbers: tuple[int, ...],
    message: str,
    agent: AgentProfile,
) -> None:
    now = timezone.now()
    for stage in ProjectStage.objects.select_for_update().filter(
        project=project, number__in=stage_numbers
    ):
        if stage.status == ProjectStage.Status.COMPLETED:
            continue
        stage.status = ProjectStage.Status.IN_PROGRESS
        stage.responsible_agent = agent
        stage.last_message = message[:2000]
        if stage.started_at is None:
            stage.started_at = now
        stage.save(
            update_fields=(
                "status",
                "responsible_agent",
                "last_message",
                "started_at",
                "updated_at",
            )
        )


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
                ProjectStage.objects.filter(project=project, number__in=spec.stage_numbers).update(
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
            agent, block_message = _available_agent_for_position(spec)
            if agent is None:
                if block_message:
                    _block_project_stage(
                        run,
                        project,
                        spec.stage_numbers,
                        block_message,
                    )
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
                step = WorkflowStep(
                    run=run,
                    agent=agent,
                    key=spec.key,
                    title=spec.title,
                    sequence=spec.sequence,
                    base_branch=previous_branch,
                )
                step.prompt = _build_prompt(
                    run, spec, previous_steps, previous_branch, str(step.pk), agent
                )
                step.save()
            _mark_stages_started(
                project,
                spec.stage_numbers,
                f"{agent.name} получил задачу: {spec.title}.",
                agent,
            )
            Project.objects.filter(pk=project.pk).update(
                status=Project.Status.ACTIVE, updated_at=timezone.now()
            )
            run.status = WorkflowRun.Status.RUNNING
            run.save(update_fields=("status", "updated_at"))
            return str(step.pk)
    except IntegrityError:
        return None


def ensure_initial_intake_step(run_id: str) -> str | None:
    """Return the existing intake step or create it through normal workflow rules."""
    run = WorkflowRun.objects.filter(pk=run_id).first()
    if run is None:
        return None
    existing_step_id = run.steps.filter(key="intake").values_list("pk", flat=True).first()
    if existing_step_id:
        return str(existing_step_id)
    if run.steps.exists():
        return None

    step_id = _prepare_next_step(run_id)
    if step_id:
        intake_step_id = WorkflowStep.objects.filter(pk=step_id, key="intake").values_list(
            "pk", flat=True
        ).first()
        if intake_step_id:
            return str(intake_step_id)
    existing_step_id = WorkflowStep.objects.filter(run_id=run_id, key="intake").values_list(
        "pk", flat=True
    ).first()
    return str(existing_step_id) if existing_step_id else None


def _dispatch_step(step_id: str) -> bool:  # noqa: PLR0911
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
            agent = AgentProfile.objects.select_for_update().get(pk=step.agent_id)
            if not agent.is_hired or not agent.is_active:
                spec = PROJECT_PIPELINE_BY_KEY.get(step.key)
                if spec is None:
                    return False
                replacement, block_message = _available_agent_for_position(spec)
                if replacement is None:
                    if block_message:
                        _block_project_stage(
                            step.run,
                            project,
                            spec.stage_numbers,
                            block_message,
                        )
                    return False
                previous_steps = list(
                    step.run.steps.filter(status=WorkflowStep.Status.SUCCEEDED)
                    .select_related("agent")
                    .order_by("sequence", "created_at")
                )
                step.agent = replacement
                step.prompt = _build_prompt(
                    step.run,
                    spec,
                    previous_steps,
                    step.base_branch,
                    str(step.pk),
                    replacement,
                )
                step.save(update_fields=("agent", "prompt", "updated_at"))
                agent = replacement
            if agent.is_on_vacation:
                spec = PROJECT_PIPELINE_BY_KEY.get(step.key)
                if spec:
                    ProjectStage.objects.filter(
                        project=project,
                        number__in=spec.stage_numbers,
                    ).update(
                        status=ProjectStage.Status.BLOCKED,
                        last_message=(
                            f"{agent.name} в отпуске. Продолжение после возвращения сотрудника."
                        ),
                    )
                WorkflowRun.objects.filter(pk=step.run_id).update(
                    status=WorkflowRun.Status.WAITING,
                    updated_at=timezone.now(),
                )
                return False

            record_workflow_event(
                step_id=step.pk,
                source=WorkflowEvent.Source.SYSTEM,
                event_type="step.assigned",
                message=(
                    f"{agent.name} получил задачу «{step.title}» по проекту «{project.name}»."
                ),
                external_id=f"step-assigned:{step.pk}",
            )
            task_id = enqueue_dsh_execution(
                step_id=str(step.pk),
                prompt=step.prompt,
                task_id=f"workflow-step-{step.pk}",
            )
            WorkflowStep.objects.filter(pk=step.pk, celery_task_id="").update(
                celery_task_id=task_id,
                updated_at=timezone.now(),
            )
            spec = PROJECT_PIPELINE_BY_KEY.get(step.key)
            if spec:
                _mark_stages_started(
                    project,
                    spec.stage_numbers,
                    f"{agent.name} получил задачу: {step.title}.",
                    agent,
                )
            Project.objects.filter(pk=project.pk).update(
                status=Project.Status.ACTIVE, updated_at=timezone.now()
            )
            WorkflowRun.objects.filter(pk=step.run_id).update(
                status=WorkflowRun.Status.RUNNING,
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
