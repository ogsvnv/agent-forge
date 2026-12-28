"""Authenticated API for the employee directory and personal task lists."""

import json
import uuid
from http import HTTPStatus
from io import BytesIO
from pathlib import PurePath

from accounts.decorators import api_login_required
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import HttpResponse, JsonResponse, QueryDict
from django.http.multipartparser import MultiPartParserError
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods

from agents.models import AgentPosition, AgentProfile, AgentTask

MAX_TASK_TITLE_LENGTH = 160
MAX_TASK_DESCRIPTION_LENGTH = 5000
MAX_EMPLOYEE_NAME_LENGTH = 80
MAX_EMPLOYEE_ROLE_LENGTH = 100
MAX_INSTRUCTIONS_LENGTH = 50000
MAX_DUTIES_LENGTH = 50000
MAX_AVATAR_URL_LENGTH = 500
PROFILE_FIELDS = (
    "name",
    "role",
    "position_id",
    "duties",
    "instructions",
    "avatar_url",
    "remove_avatar",
    "director_enabled",
    "director_interval_minutes",
)
DIRECTOR_SETTINGS_FIELDS = frozenset({"director_enabled", "director_interval_minutes"})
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
        "position_workflow_key": (agent.position.workflow_key if agent.position_id else None),
        "duties": agent.duties,
        "instructions": agent.instructions,
        "avatar_url": avatar_url,
        "is_hired": agent.is_hired,
        "is_on_vacation": agent.is_on_vacation,
        "director_enabled": agent.director_enabled,
        "director_interval_minutes": agent.director_interval_minutes,
        "director_last_run_at": (
            agent.director_last_run_at.isoformat() if agent.director_last_run_at else None
        ),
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


def _parse_bool(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    return None


def _name_update(payload, updates: dict) -> str | None:
    if "name" not in payload:
        return None
    name = payload["name"]
    if not isinstance(name, str) or not name.strip():
        return "Укажите имя сотрудника."
    name = name.strip()
    if len(name) > MAX_EMPLOYEE_NAME_LENGTH:
        return f"Имя должно быть до {MAX_EMPLOYEE_NAME_LENGTH} символов."
    updates["name"] = name
    updates["initials"] = _employee_initials(name)
    return None


def _position_update(payload, updates: dict) -> str | None:
    if "position_id" not in payload and "role" not in payload:
        return None
    pending = False
    if "position_id" in payload:
        try:
            position_id = int(payload["position_id"])
        except (TypeError, ValueError):
            return "Некорректная должность."
        position = AgentPosition.objects.filter(pk=position_id).first()
        if position is None:
            return "Должность не найдена."
    else:
        role = payload["role"]
        if not isinstance(role, str) or not role.strip():
            return "Укажите должность сотрудника."
        role = role.strip()
        if len(role) > MAX_EMPLOYEE_ROLE_LENGTH:
            return f"Должность должна быть до {MAX_EMPLOYEE_ROLE_LENGTH} символов."
        # Defer creation until the transaction in _update_profile so a later
        # validation failure cannot leave an orphan position behind.
        updates["_pending_role"] = role
        pending = True
    if not pending:
        updates["position"] = position
        updates["role"] = position.name
    return None


def _text_field_update(payload, field, limit, label, updates: dict) -> str | None:
    if field not in payload:
        return None
    value = payload[field]
    if not isinstance(value, str):
        return f"{label} должна быть текстом."
    if len(value) > limit:
        return f"{label} не должна превышать {limit} символов."
    updates[field] = value
    return None


def _profile_text_updates(payload, updates: dict) -> str | None:
    """Validate name, position, duties and instructions; return an error or None."""
    for updater in (
        lambda: _name_update(payload, updates),
        lambda: _position_update(payload, updates),
        lambda: _text_field_update(
            payload, "duties", MAX_DUTIES_LENGTH, "Должностные обязанности", updates
        ),
        lambda: _text_field_update(
            payload, "instructions", MAX_INSTRUCTIONS_LENGTH, "Инструкция", updates
        ),
    ):
        error = updater()
        if error:
            return error
    return None


def _profile_avatar_updates(payload, uploaded_avatar, updates: dict) -> str | None:
    """Validate avatar fields; return an error or None."""
    remove_avatar = None
    if "remove_avatar" in payload:
        remove_avatar = _parse_bool(payload["remove_avatar"])
        if remove_avatar is None:
            return "Некорректное значение remove_avatar."

    if "avatar_url" in payload:
        value = payload["avatar_url"]
        if not isinstance(value, str):
            return "Ссылка на аватар должна быть текстом."
        value = value.strip()
        if len(value) > MAX_AVATAR_URL_LENGTH:
            return "Ссылка на аватар слишком длинная."
        if value and not value.startswith(("http://", "https://")):
            return "Ссылка на аватар должна начинаться с http:// или https://."
        updates["avatar_url"] = value

    if uploaded_avatar:
        avatar_error = _validate_avatar(uploaded_avatar)
        if avatar_error:
            return avatar_error
        updates["avatar"] = uploaded_avatar
        updates["avatar_url"] = ""
    elif remove_avatar:
        updates["avatar"] = ""
        updates["avatar_url"] = ""
    elif "avatar_url" in updates:
        updates["avatar"] = ""
    return None


def _director_settings_updates(agent, payload, updates: dict) -> str | None:
    """Validate director-only automation settings."""
    submitted_fields = DIRECTOR_SETTINGS_FIELDS.intersection(payload)
    if not submitted_fields:
        return None
    if agent.slug != "director":
        return "Настройки автоматизации доступны только в профиле директора."

    if "director_enabled" in payload:
        enabled = _parse_bool(payload["director_enabled"])
        if enabled is None:
            return "Параметр автоматизации директора должен быть логическим значением."
        updates["director_enabled"] = enabled

    if "director_interval_minutes" in payload:
        value = payload["director_interval_minutes"]
        if isinstance(value, bool):
            return "Интервал должен быть целым числом от 1 до 1440 минут."
        if isinstance(value, int):
            interval = value
        elif isinstance(value, str) and value.strip().isdigit():
            interval = int(value.strip())
        else:
            return "Интервал должен быть целым числом от 1 до 1440 минут."
        if not 1 <= interval <= 1440:
            return "Интервал должен быть от 1 до 1440 минут."
        updates["director_interval_minutes"] = interval

    return None


def _profile_updates(payload, uploaded_avatar) -> tuple[str | None, dict]:
    """Validate profile edit fields and return (error, updates)."""
    updates: dict = {}
    error = _profile_text_updates(payload, updates)
    if error:
        return error, {}
    error = _profile_avatar_updates(payload, uploaded_avatar, updates)
    if error:
        return error, {}
    return None, updates


def _get_or_create_position(name: str) -> AgentPosition:
    position = AgentPosition.objects.filter(name__iexact=name).first()
    if position is not None:
        return position
    normalized_name = name.casefold()
    existing = next(
        (item for item in AgentPosition.objects.all() if item.name.casefold() == normalized_name),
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
            last_order = AgentProfile.objects.aggregate(value=Max("sort_order"))["value"] or 0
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


def _parse_patch_payload(request) -> tuple[dict | QueryDict, object | None] | None:
    """Parse a PATCH body as JSON or form data; return None if malformed."""
    if request.content_type == "application/json":
        payload = _parse_payload(request)
        return (payload, None) if payload is not None else None
    # Django populates request.POST/FILES only for POST, so parse
    # form-encoded PATCH bodies explicitly.
    if request.content_type == "multipart/form-data":
        try:
            payload, uploaded_files = request.parse_file_upload(request.META, BytesIO(request.body))
        except (MultiPartParserError, UnicodeDecodeError, ValueError):
            return None
        return payload, uploaded_files.get("avatar")
    if request.content_type == "application/x-www-form-urlencoded":
        try:
            return QueryDict(request.body.decode("utf-8")), None
        except UnicodeDecodeError:
            return None
    return QueryDict(), None


def _update_vacation(agent, is_on_vacation):
    """Toggle vacation and return the serialized profile response."""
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
    return JsonResponse({"agent": _serialize_agent(agent, include_tasks=True), "detail": detail})


def _update_profile(agent, payload, uploaded_avatar):
    """Apply validated profile edits and return the serialized profile."""
    error, updates = _profile_updates(payload, uploaded_avatar)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    error = _director_settings_updates(agent, payload, updates)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    if not updates:
        return JsonResponse({"agent": _serialize_agent(agent, include_tasks=True)})

    old_avatar_name = agent.avatar.name if agent.avatar else ""
    old_avatar_storage = agent.avatar.storage if agent.avatar else None
    with transaction.atomic():
        agent = AgentProfile.objects.select_for_update().get(pk=agent.pk)
        if "_pending_role" in updates:
            position = _get_or_create_position(updates.pop("_pending_role"))
            updates["position"] = position
            updates["role"] = position.name
        for field, value in updates.items():
            setattr(agent, field, value)
        agent.save(update_fields=(*updates, "updated_at"))
        if "avatar" in updates and old_avatar_name:
            new_avatar_name = agent.avatar.name if agent.avatar else ""
            if new_avatar_name != old_avatar_name and old_avatar_storage is not None:
                transaction.on_commit(lambda: old_avatar_storage.delete(old_avatar_name))
    return JsonResponse({"agent": _serialize_agent(agent, include_tasks=True)})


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
        parsed = _parse_patch_payload(request)
        if parsed is None:
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )
        payload, uploaded_avatar = parsed
        has_profile_edit = any(field in payload for field in PROFILE_FIELDS) or bool(
            uploaded_avatar
        )
        if not has_profile_edit:
            if not isinstance(payload.get("is_on_vacation"), bool):
                return JsonResponse(
                    {"detail": "Передайте логическое значение is_on_vacation."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            return _update_vacation(agent, payload["is_on_vacation"])
        return _update_profile(agent, payload, uploaded_avatar)

    if request.method == "DELETE":
        return _delete_agent(agent)

    return JsonResponse({"agent": _serialize_agent(agent, include_tasks=True)})


def _delete_agent(agent):
    """Dismiss an employee, removing workflow history and the avatar file."""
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

    from projects.models import ProjectTask  # noqa: PLC0415

    avatar_name = agent.avatar.name if agent.avatar else ""
    avatar_storage = agent.avatar.storage if agent.avatar else None
    with transaction.atomic():
        locked_agent = AgentProfile.objects.select_for_update().get(pk=agent.pk)
        if ProjectTask.objects.filter(executor=locked_agent).exists():
            return JsonResponse(
                {
                    "detail": (
                        "Нельзя уволить сотрудника, пока на него назначены общие задачи. "
                        "Сначала переназначьте или удалите эти задачи."
                    )
                },
                status=HTTPStatus.CONFLICT,
            )
        # Remove workflow history first because WorkflowStep protects its employee.
        locked_agent.steps.all().delete()
        locked_agent.delete()
        if avatar_name and avatar_storage is not None:
            transaction.on_commit(lambda: avatar_storage.delete(avatar_name))
    return HttpResponse(status=HTTPStatus.NO_CONTENT)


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
