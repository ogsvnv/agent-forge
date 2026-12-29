"""API for workflow tasks of a project (dependency-aware execution units)."""

import json
import logging
from http import HTTPStatus
from uuid import UUID

from accounts.decorators import api_login_required
from agents.models import AgentProfile
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from workflows.models import WorkflowTask
from workflows.orchestration import create_workflow_task, validate_base_branch

from projects.models import Project

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 160
MAX_DESCRIPTION_LENGTH = 5000
EDITABLE_TASK_STATUSES = {WorkflowTask.Status.QUEUED}


def _schedule_task_dispatch() -> None:
    """Wake the workflow dispatcher after a task is created or edited."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    try:
        dispatch_project_workflows.delay()
    except Exception:
        logger.exception("Unable to schedule DSH dispatch after workflow task change")


def _parse_payload(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _serialize_workflow_task(task: WorkflowTask) -> dict:
    return {
        "id": str(task.pk),
        "project": (
            {"id": str(task.project_id), "name": task.project.name} if task.project_id else None
        ),
        "agent": (
            {
                "id": task.agent.slug,
                "name": task.agent.name,
                "role": task.agent.role,
            }
            if task.agent_id
            else None
        ),
        "title": task.title,
        "description": task.description,
        "base_branch": task.base_branch,
        "status": task.status,
        "status_label": task.get_status_display(),
        "result": task.result,
        "sequence": task.sequence,
        "dependencies": [
            {"id": str(dependency.pk), "title": dependency.title}
            for dependency in task.dependencies.all()
        ],
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


def _resolve_agent(
    payload: dict, project: Project
) -> tuple[AgentProfile | None, JsonResponse | None]:
    agent_id = payload.get("agent_id")
    if agent_id is None or not isinstance(agent_id, str) or not agent_id.strip():
        return None, JsonResponse(
            {"detail": "Укажите сотрудника (agent_id)."},
            status=HTTPStatus.BAD_REQUEST,
        )
    agent = AgentProfile.objects.filter(
        slug=agent_id.strip(), is_hired=True, is_active=True
    ).first()
    if agent is None:
        return None, JsonResponse(
            {"detail": "Сотрудник не найден, не нанят или отключён."},
            status=HTTPStatus.NOT_FOUND,
        )
    if not project.team_members.filter(pk=agent.pk).exists():
        return None, JsonResponse(
            {"detail": "Сотрудник не входит в команду этого проекта."},
            status=HTTPStatus.BAD_REQUEST,
        )
    return agent, None


def _resolve_dependencies(
    project: Project, raw: object
) -> tuple[list[WorkflowTask], JsonResponse | None]:
    if raw is None:
        return [], None
    if not isinstance(raw, list) or not all(isinstance(item, str) for item in raw):
        return [], JsonResponse(
            {"detail": "Поле dependencies должно быть списком идентификаторов."},
            status=HTTPStatus.BAD_REQUEST,
        )
    ids: list[UUID] = []
    for item in raw:
        try:
            ids.append(UUID(item))
        except ValueError:
            return [], JsonResponse(
                {"detail": "Некорректный идентификатор зависимости."},
                status=HTTPStatus.BAD_REQUEST,
            )
    dependencies = list(WorkflowTask.objects.filter(project=project, pk__in=ids).prefetch_related())
    if len(dependencies) != len(set(ids)):
        return [], JsonResponse(
            {"detail": "Одна из зависимостей не найдена в проекте."},
            status=HTTPStatus.NOT_FOUND,
        )
    return dependencies, None


def _validate_text_field(payload: dict, field: str, *, required: bool, max_length: int):
    value = payload.get(field)
    if value is None:
        if required:
            return None, JsonResponse(
                {"detail": f"Укажите поле {field}."},
                status=HTTPStatus.BAD_REQUEST,
            )
        return "", None
    if not isinstance(value, str):
        return None, JsonResponse(
            {"detail": f"Поле {field} должно быть строкой."},
            status=HTTPStatus.BAD_REQUEST,
        )
    value = value.strip()
    if required and not value:
        return None, JsonResponse(
            {"detail": f"Укажите поле {field}."},
            status=HTTPStatus.BAD_REQUEST,
        )
    if len(value) > max_length:
        return None, JsonResponse(
            {"detail": f"Поле {field} не должно превышать {max_length} символов."},
            status=HTTPStatus.BAD_REQUEST,
        )
    return value, None


def _validate_base_branch(value: object) -> tuple[str | None, JsonResponse | None]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, JsonResponse(
            {"detail": "Поле base_branch должно быть строкой."},
            status=HTTPStatus.BAD_REQUEST,
        )
    try:
        return validate_base_branch(value), None
    except ValueError as error:
        return None, JsonResponse({"detail": str(error)}, status=HTTPStatus.BAD_REQUEST)


@api_login_required
@require_http_methods(["GET", "POST"])
def workflow_task_list(request, project_id):  # noqa: PLR0911
    """List workflow tasks of a project or create a new one."""
    project = get_object_or_404(Project.objects.all(), pk=project_id)
    if request.method == "POST":
        payload = _parse_payload(request)
        if payload is None:
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )
        title, error = _validate_text_field(
            payload, "title", required=True, max_length=MAX_TITLE_LENGTH
        )
        if error is not None:
            return error
        description, error = _validate_text_field(
            payload, "description", required=False, max_length=MAX_DESCRIPTION_LENGTH
        )
        if error is not None:
            return error
        base_branch, error = _validate_base_branch(payload.get("base_branch", "main"))
        if error is not None:
            return error
        agent, error = _resolve_agent(payload, project)
        if error is not None:
            return error
        dependencies, error = _resolve_dependencies(project, payload.get("dependencies"))
        if error is not None:
            return error
        try:
            with transaction.atomic():
                task = create_workflow_task(
                    project=project,
                    agent=agent,
                    title=title,
                    description=description or "",
                    dependencies=dependencies,
                    base_branch=base_branch or "main",
                )
        except IntegrityError:
            return JsonResponse(
                {"detail": "У сотрудника уже есть активная задача."},
                status=HTTPStatus.CONFLICT,
            )
        _schedule_task_dispatch()
        return JsonResponse(
            {"task": _serialize_workflow_task(task)},
            status=HTTPStatus.CREATED,
        )

    tasks = (
        WorkflowTask.objects.filter(project=project)
        .select_related("agent")
        .prefetch_related("dependencies")
        .order_by("created_at")
    )
    return JsonResponse({"tasks": [_serialize_workflow_task(task) for task in tasks]})


@api_login_required
@require_http_methods(["GET", "PATCH"])
def workflow_task_detail(request, project_id, task_id):  # noqa: PLR0911, PLR0912
    """Return one workflow task or edit it while it is still queued."""
    project = get_object_or_404(Project.objects.all(), pk=project_id)
    task = get_object_or_404(
        WorkflowTask.objects.select_related("agent").prefetch_related("dependencies"),
        project=project,
        pk=task_id,
    )
    if request.method == "GET":
        return JsonResponse({"task": _serialize_workflow_task(task)})

    if task.status not in EDITABLE_TASK_STATUSES:
        return JsonResponse(
            {"detail": "Задача уже запущена или завершена и не может быть изменена."},
            status=HTTPStatus.CONFLICT,
        )
    payload = _parse_payload(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."},
            status=HTTPStatus.BAD_REQUEST,
        )
    updates: dict = {}
    if "title" in payload:
        title, error = _validate_text_field(
            payload, "title", required=True, max_length=MAX_TITLE_LENGTH
        )
        if error is not None:
            return error
        updates["title"] = title
    if "description" in payload:
        description, error = _validate_text_field(
            payload, "description", required=False, max_length=MAX_DESCRIPTION_LENGTH
        )
        if error is not None:
            return error
        updates["description"] = description
    if "base_branch" in payload:
        base_branch, error = _validate_base_branch(payload.get("base_branch"))
        if error is not None:
            return error
        updates["base_branch"] = base_branch
    agent = None
    if "agent_id" in payload:
        agent, error = _resolve_agent(payload, project)
        if error is not None:
            return error
        updates["agent"] = agent
    dependencies = None
    if "dependencies" in payload:
        dependencies, error = _resolve_dependencies(project, payload.get("dependencies"))
        if error is not None:
            return error
        if any(dependency.pk == task.pk for dependency in dependencies):
            return JsonResponse(
                {"detail": "Задача не может зависеть от самой себя."},
                status=HTTPStatus.BAD_REQUEST,
            )
    try:
        with transaction.atomic():
            if updates:
                for field, value in updates.items():
                    setattr(task, field, value)
                task.save(update_fields=[*updates.keys(), "updated_at"])
            if dependencies is not None:
                task.dependencies.set(dependencies)
    except IntegrityError:
        return JsonResponse(
            {"detail": "У сотрудника уже есть активная задача."},
            status=HTTPStatus.CONFLICT,
        )
    _schedule_task_dispatch()
    task.refresh_from_db()
    return JsonResponse({"task": _serialize_workflow_task(task)})
