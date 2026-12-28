"""Authenticated API for the employee directory and personal task lists."""

import json
import uuid
from http import HTTPStatus
from pathlib import PurePath

from accounts.decorators import api_login_required
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods

from agents.models import AgentPosition, AgentProfile, AgentTask

MAX_TASK_TITLE_LENGTH = 160
MAX_TASK_DESCRIPTION_LENGTH = 5000
MAX_EMPLOYEE_NAME_LENGTH = 80
MAX_EMPLOYEE_ROLE_LENGTH = 100
MAX_INSTRUCTIONS_LENGTH = 50000
MAX_AVATAR_SIZE = 2 * 1024 * 1024
AVATAR_SIGNATURES = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".webp": b"RIFF",
}


def _parse_payload(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _serialize_task(task: AgentTask) -> dict:
    return {
        "id": task.pk,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "status_label": task.get_status_display(),
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


def _serialize_agent(agent: AgentProfile, *, include_tasks: bool = False) -> dict:
    task_count = agent.task_count if hasattr(agent, "task_count") else agent.tasks.count()
    avatar_url = agent.avatar.url if agent.avatar else agent.avatar_url
    payload = {
        "id": agent.slug,
        "name": agent.name,
        "initials": agent.initials,
        "role": agent.role,
        "position_id": agent.position_id,
        "position_name": agent.position.name if agent.position_id else agent.role,
        "position_workflow_key": (
            agent.position.workflow_key if agent.position_id else None
        ),
        "duties": agent.duties,
        "instructions": agent.instructions,
        "avatar_url": avatar_url,
        "is_hired": agent.is_hired,
        "is_on_vacation": agent.is_on_vacation,
        "tasks_count": task_count,
    }
    if include_tasks:
        payload["tasks"] = [_serialize_task(task) for task in agent.tasks.all()]
    return payload


def _validate_avatar(uploaded_file) -> str | None:
    if uploaded_file.size > MAX_AVATAR_SIZE:
        return "Размер аватара не должен превышать 2 МБ."

    extension = PurePath(uploaded_file.name).suffix.lower()
    signature_check = AVATAR_SIGNATURES.get(extension)
    if signature_check is None:
        return "Поддерживаются изображения PNG, JPEG и WEBP."

    header = uploaded_file.read(12)
    uploaded_file.seek(0)
    if extension == ".webp":
        is_valid = header[:4] == signature_check and header[8:12] == b"WEBP"
    else:
        is_valid = header.startswith(signature_check)
    if not is_valid:
        return "Файл не похож на изображение выбранного формата."
    return None


def _employee_slug(name: str) -> str:
    base = slugify(name)[:22] or "employee"
    if AgentProfile.objects.filter(slug=base).exists():
        return f"{base[:22]}-{uuid.uuid4().hex[:8]}"
    return base


def _employee_initials(name: str) -> str:
    parts = name.split()
    initials = "".join(part[0] for part in parts[:2]) if len(parts) > 1 else name[:2]
    return initials.upper()[:4]


def _get_or_create_position(name: str) -> AgentPosition:
    position = AgentPosition.objects.filter(name__iexact=name).first()
    if position is not None:
        return position
    normalized_name = name.casefold()
    existing = next(
        (
            item
            for item in AgentPosition.objects.all()
            if item.name.casefold() == normalized_name
        ),
        None,
    )
    return existing or AgentPosition.objects.create(name=name)


@api_login_required
@require_http_methods(["GET", "POST"])
def agent_list(request):  # noqa: PLR0911
    """List active employees or hire a new employee with an AGENTS.md instruction."""
    if request.method == "POST":
        if request.content_type == "application/json":
            payload = _parse_payload(request)
            uploaded_avatar = None
        else:
            payload = request.POST
            uploaded_avatar = request.FILES.get("avatar")

        if payload is None:
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )

        name = payload.get("name", "")
        role = payload.get("role", "")
        instructions = payload.get("instructions", "")
        if not all(isinstance(value, str) for value in (name, role, instructions)):
            return JsonResponse(
                {"detail": "Имя, должность и инструкция должны быть текстом."},
                status=HTTPStatus.BAD_REQUEST,
            )
        name = name.strip()
        role = role.strip()
        instructions = instructions.strip()
        if not name or not role:
            return JsonResponse(
                {"detail": "Укажите имя и должность сотрудника."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if len(name) > MAX_EMPLOYEE_NAME_LENGTH or len(role) > MAX_EMPLOYEE_ROLE_LENGTH:
            return JsonResponse(
                {
                    "detail": (
                        f"Имя должно быть до {MAX_EMPLOYEE_NAME_LENGTH}, "
                        f"а должность — до {MAX_EMPLOYEE_ROLE_LENGTH} символов."
                    )
                },
                status=HTTPStatus.BAD_REQUEST,
            )
        if len(instructions) > MAX_INSTRUCTIONS_LENGTH:
            return JsonResponse(
                {"detail": "Инструкция не должна превышать 50 000 символов."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if uploaded_avatar:
            avatar_error = _validate_avatar(uploaded_avatar)
            if avatar_error:
                return JsonResponse(
                    {"detail": avatar_error},
                    status=HTTPStatus.BAD_REQUEST,
                )

        with transaction.atomic():
            position = _get_or_create_position(role)
            last_order = (
                AgentProfile.objects.aggregate(value=Max("sort_order"))["value"] or 0
            )
            agent = AgentProfile.objects.create(
                slug=_employee_slug(name),
                name=name,
                initials=_employee_initials(name),
                role=position.name,
                position=position,
                instructions=instructions,
                is_hired=True,
                sort_order=last_order + 10,
                avatar=uploaded_avatar or "",
            )
            transaction.on_commit(_schedule_workflow_dispatch, robust=True)
        return JsonResponse(
            {"agent": _serialize_agent(agent)},
            status=HTTPStatus.CREATED,
        )

    agents = (
        AgentProfile.objects.filter(is_active=True)
        .select_related("position")
        .filter(Q(is_hired=True) | Q(slug="director"))
        .annotate(task_count=Count("tasks"))
    )
    return JsonResponse({"agents": [_serialize_agent(agent) for agent in agents]})


@api_login_required
@require_http_methods(["GET"])
def position_list(request):
    """Return the reusable position dictionary for the hiring form."""
    positions = AgentPosition.objects.all()
    return JsonResponse(
        {
            "positions": [
                {
                    "id": position.pk,
                    "name": position.name,
                    "workflow_key": position.workflow_key,
                }
                for position in positions
            ]
        }
    )


def _schedule_workflow_dispatch() -> None:
    """Wake project workflows after an employee returns from vacation."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    dispatch_project_workflows.delay()


@api_login_required
@require_http_methods(["GET", "PATCH", "DELETE"])
def agent_detail(request, agent_slug):
    """Return one employee profile together with its persisted tasks."""
    agent = get_object_or_404(
        AgentProfile.objects.prefetch_related("tasks"),
        slug=agent_slug,
        is_active=True,
    )
    if request.method == "PATCH":
        payload = _parse_payload(request)
        if payload is None or not isinstance(payload.get("is_on_vacation"), bool):
            return JsonResponse(
                {"detail": "Передайте логическое значение is_on_vacation."},
                status=HTTPStatus.BAD_REQUEST,
            )

        is_on_vacation = payload["is_on_vacation"]
        with transaction.atomic():
            agent = AgentProfile.objects.select_for_update().get(pk=agent.pk)
            agent.is_on_vacation = is_on_vacation
            agent.save(update_fields=("is_on_vacation", "updated_at"))
            if not is_on_vacation:
                transaction.on_commit(_schedule_workflow_dispatch, robust=True)

        detail = (
            "Отпуск включён. Текущее задание завершится, новые задания назначаться не будут."
            if is_on_vacation
            else "Сотрудник вернулся из отпуска. Ожидающие задания снова доступны."
        )
        return JsonResponse(
            {"agent": _serialize_agent(agent, include_tasks=True), "detail": detail}
        )

    if request.method == "DELETE":
        if not agent.is_hired:
            return JsonResponse(
                {"detail": "Системных сотрудников и директора нельзя уволить."},
                status=HTTPStatus.FORBIDDEN,
            )

        from workflows.events import ACTIVE_STEP_STATUSES  # noqa: PLC0415

        if agent.steps.filter(status__in=ACTIVE_STEP_STATUSES).exists():
            return JsonResponse(
                {
                    "detail": (
                        "Нельзя уволить сотрудника, пока у него есть активная задача workflow. "
                        "Сначала завершите или отмените её."
                    )
                },
                status=HTTPStatus.CONFLICT,
            )

        avatar_name = agent.avatar.name if agent.avatar else ""
        avatar_storage = agent.avatar.storage if agent.avatar else None
        with transaction.atomic():
            # Remove workflow history first because WorkflowStep protects its employee.
            agent.steps.all().delete()
            agent.delete()
            if avatar_name and avatar_storage is not None:
                transaction.on_commit(lambda: avatar_storage.delete(avatar_name))
        return HttpResponse(status=HTTPStatus.NO_CONTENT)

    return JsonResponse({"agent": _serialize_agent(agent, include_tasks=True)})


@api_login_required
@require_http_methods(["POST"])
def agent_task_list(request, agent_slug):
    """Add a task to an employee's personal task list."""
    agent = get_object_or_404(AgentProfile, slug=agent_slug, is_active=True)
    payload = _parse_payload(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."},
            status=HTTPStatus.BAD_REQUEST,
        )

    title = payload.get("title", "")
    description = payload.get("description", "")
    if not isinstance(title, str) or not isinstance(description, str):
        return JsonResponse(
            {"detail": "Название и описание задачи должны быть строками."},
            status=HTTPStatus.BAD_REQUEST,
        )

    title = title.strip()
    description = description.strip()
    if not title:
        return JsonResponse(
            {"detail": "Укажите название задачи."},
            status=HTTPStatus.BAD_REQUEST,
        )
    if len(title) > MAX_TASK_TITLE_LENGTH or len(description) > MAX_TASK_DESCRIPTION_LENGTH:
        return JsonResponse(
            {
                "detail": (
                    f"Название не должно превышать {MAX_TASK_TITLE_LENGTH}, "
                    f"а описание — {MAX_TASK_DESCRIPTION_LENGTH} символов."
                )
            },
            status=HTTPStatus.BAD_REQUEST,
        )

    task = AgentTask.objects.create(
        agent=agent,
        title=title,
        description=description,
    )
    return JsonResponse({"task": _serialize_task(task)}, status=HTTPStatus.CREATED)


@api_login_required
@require_http_methods(["PATCH", "DELETE"])
def agent_task_detail(request, agent_slug, task_id):
    """Update a task status or remove a task from an employee's list."""
    agent = get_object_or_404(AgentProfile, slug=agent_slug, is_active=True)
    task = get_object_or_404(AgentTask, agent=agent, pk=task_id)

    if request.method == "DELETE":
        task.delete()
        return HttpResponse(status=HTTPStatus.NO_CONTENT)

    payload = _parse_payload(request)
    if payload is None or not isinstance(payload.get("status"), str):
        return JsonResponse(
            {"detail": "Укажите корректный статус задачи."},
            status=HTTPStatus.BAD_REQUEST,
        )

    status = payload["status"]
    if status not in AgentTask.Status.values:
        return JsonResponse(
            {"detail": "Неизвестный статус задачи."},
            status=HTTPStatus.BAD_REQUEST,
        )

    task.status = status
    task.save(update_fields=("status", "updated_at"))
    return JsonResponse({"task": _serialize_task(task)})
