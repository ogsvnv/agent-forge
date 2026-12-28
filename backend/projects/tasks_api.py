"""API for company-wide project tasks and their assignment options."""

import json
from http import HTTPStatus
from uuid import UUID

from accounts.decorators import api_login_required
from agents.models import AgentPosition, AgentProfile
from django.core.paginator import EmptyPage, Paginator
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods

from projects.models import Project, ProjectTask

MAX_TITLE_LENGTH = 160
MAX_DESCRIPTION_LENGTH = 5000
DEFAULT_TASK_PAGE_SIZE = 20
MAX_TASK_PAGE_SIZE = 100
EDITABLE_FIELDS = {
    "title",
    "description",
    "project_id",
    "position_id",
    "executor_id",
    "status",
}


def _parse_payload(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _serialize_task(task: ProjectTask) -> dict:
    return {
        "id": task.pk,
        "title": task.title,
        "description": task.description,
        "project": (
            {"id": str(task.project_id), "name": task.project.name} if task.project_id else None
        ),
        "position": {"id": task.position_id, "name": task.position.name},
        "executor": {
            "id": task.executor.slug,
            "name": task.executor.name,
            "role": task.executor.role,
        },
        "status": task.status,
        "status_label": task.get_status_display(),
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


def _resolve_assignment(position_value, executor_value, *, allow_vacation=False):
    """Resolve and validate a hired employee for the selected position."""
    if isinstance(position_value, bool):
        return None, None, "Выберите должность."
    try:
        position_id = int(position_value)
    except (TypeError, ValueError):
        return None, None, "Выберите должность."

    position = AgentPosition.objects.filter(pk=position_id).first()
    if position is None:
        return None, None, "Выбранная должность не найдена."
    if not isinstance(executor_value, str) or not executor_value.strip():
        return None, None, "Выберите исполнителя."

    executor_query = AgentProfile.objects.select_for_update().filter(
        slug=executor_value.strip(),
        position=position,
        is_hired=True,
        is_active=True,
    )
    if not allow_vacation:
        executor_query = executor_query.filter(is_on_vacation=False)
    executor = executor_query.first()
    if executor is None:
        return (
            None,
            None,
            "Исполнитель не найден, не нанят, находится в отпуске "
            "или не занимает выбранную должность.",
        )
    return position, executor, None


def _resolve_project(project_value):
    """Resolve an optional project UUID."""
    if project_value in (None, ""):
        return None, None
    if not isinstance(project_value, str):
        return None, "Некорректный идентификатор проекта."
    try:
        project_id = UUID(project_value)
    except ValueError:
        return None, "Некорректный идентификатор проекта."
    project = Project.objects.filter(pk=project_id).first()
    if project is None:
        return None, "Проект не найден."
    return project, None


def _parse_positive_int(value, field_name, *, default, maximum=None):
    """Parse a positive integer query parameter and return a validation error if needed."""
    if value is None:
        return default, None
    try:
        parsed_value = int(value)
    except (TypeError, ValueError):
        return None, f"Параметр {field_name} должен быть целым числом."
    if parsed_value < 1:
        return None, f"Параметр {field_name} должен быть положительным числом."
    if maximum is not None and parsed_value > maximum:
        return None, f"Параметр {field_name} не должен превышать {maximum}."
    return parsed_value, None


@api_login_required
@require_GET
def task_options(request):
    """Return assignable employees grouped by position and available projects."""
    employees = (
        AgentProfile.objects.filter(
            is_hired=True,
            is_active=True,
            position__isnull=False,
        )
        .select_related("position")
        .order_by("position__name", "sort_order", "name")
    )
    grouped_positions: dict[int, dict] = {}
    for employee in employees:
        group = grouped_positions.setdefault(
            employee.position_id,
            {
                "id": employee.position_id,
                "name": employee.position.name,
                "employees": [],
            },
        )
        group["employees"].append(
            {
                "id": employee.slug,
                "name": employee.name,
                "role": employee.role,
                "is_on_vacation": employee.is_on_vacation,
            }
        )

    projects = Project.objects.order_by("name").values("id", "name")
    return JsonResponse(
        {
            "positions": list(grouped_positions.values()),
            "projects": [
                {"id": str(project["id"]), "name": project["name"]} for project in projects
            ],
        }
    )


@api_login_required
@require_http_methods(["GET", "POST"])
def task_list(request):  # noqa: PLR0911
    """List project tasks or create a task with a required position and executor."""
    if request.method == "GET":
        tasks = ProjectTask.objects.select_related("project", "position", "executor").all()
        status = request.GET.get("status")
        if status is not None:
            if status not in ProjectTask.Status.values:
                return JsonResponse(
                    {"detail": "Неизвестный статус задачи."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            tasks = tasks.filter(status=status)

        if "page" in request.GET or "page_size" in request.GET:
            page_number, error = _parse_positive_int(
                request.GET.get("page"),
                "page",
                default=1,
            )
            if error:
                return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

            page_size, error = _parse_positive_int(
                request.GET.get("page_size"),
                "page_size",
                default=DEFAULT_TASK_PAGE_SIZE,
                maximum=MAX_TASK_PAGE_SIZE,
            )
            if error:
                return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

            paginator = Paginator(tasks, page_size)
            try:
                page = paginator.page(page_number)
            except EmptyPage:
                return JsonResponse(
                    {"detail": "Страница задач не найдена."},
                    status=HTTPStatus.NOT_FOUND,
                )

            return JsonResponse(
                {
                    "tasks": [_serialize_task(task) for task in page.object_list],
                    "pagination": {
                        "page": page.number,
                        "page_size": page_size,
                        "total": paginator.count,
                        "pages": paginator.num_pages,
                        "has_next": page.has_next(),
                        "has_previous": page.has_previous(),
                    },
                }
            )

        return JsonResponse({"tasks": [_serialize_task(task) for task in tasks]})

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
    if len(title) > MAX_TITLE_LENGTH or len(description) > MAX_DESCRIPTION_LENGTH:
        return JsonResponse(
            {
                "detail": (
                    f"Название не должно превышать {MAX_TITLE_LENGTH}, "
                    f"а описание — {MAX_DESCRIPTION_LENGTH} символов."
                )
            },
            status=HTTPStatus.BAD_REQUEST,
        )

    with transaction.atomic():
        position, executor, error = _resolve_assignment(
            payload.get("position_id"), payload.get("executor_id")
        )
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        project, error = _resolve_project(payload.get("project_id"))
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

        task = ProjectTask.objects.create(
            title=title,
            description=description,
            project=project,
            position=position,
            executor=executor,
        )

    task = ProjectTask.objects.select_related("project", "position", "executor").get(pk=task.pk)
    return JsonResponse({"task": _serialize_task(task)}, status=HTTPStatus.CREATED)


@api_login_required
@transaction.atomic
@require_http_methods(["GET", "PATCH", "DELETE"])
def task_detail(request, task_id):  # noqa: PLR0911, PLR0912
    """Retrieve, update, or delete a company-wide project task."""
    task = get_object_or_404(
        ProjectTask.objects.select_related("project", "position", "executor"),
        pk=task_id,
    )
    if request.method == "GET":
        return JsonResponse({"task": _serialize_task(task)})

    if request.method == "DELETE":
        task.delete()
        return HttpResponse(status=HTTPStatus.NO_CONTENT)

    payload = _parse_payload(request)
    if payload is None or not payload:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."},
            status=HTTPStatus.BAD_REQUEST,
        )
    unknown_fields = set(payload) - EDITABLE_FIELDS
    if unknown_fields:
        return JsonResponse(
            {"detail": "Переданы неизвестные поля задачи."},
            status=HTTPStatus.BAD_REQUEST,
        )

    updates = {}
    if "title" in payload:
        title = payload["title"]
        if not isinstance(title, str) or not title.strip():
            return JsonResponse(
                {"detail": "Укажите название задачи."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if len(title.strip()) > MAX_TITLE_LENGTH:
            return JsonResponse(
                {"detail": f"Название не должно превышать {MAX_TITLE_LENGTH} символов."},
                status=HTTPStatus.BAD_REQUEST,
            )
        updates["title"] = title.strip()

    if "description" in payload:
        description = payload["description"]
        if not isinstance(description, str):
            return JsonResponse(
                {"detail": "Описание задачи должно быть строкой."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if len(description) > MAX_DESCRIPTION_LENGTH:
            return JsonResponse(
                {"detail": f"Описание не должно превышать {MAX_DESCRIPTION_LENGTH} символов."},
                status=HTTPStatus.BAD_REQUEST,
            )
        updates["description"] = description.strip()

    if "status" in payload:
        status = payload["status"]
        if not isinstance(status, str) or status not in ProjectTask.Status.values:
            return JsonResponse(
                {"detail": "Неизвестный статус задачи."},
                status=HTTPStatus.BAD_REQUEST,
            )
        updates["status"] = status

    assignment_fields = {"position_id", "executor_id"}
    if assignment_fields.intersection(payload):
        if not assignment_fields.issubset(payload):
            return JsonResponse(
                {"detail": "Для смены исполнителя укажите должность и исполнителя."},
                status=HTTPStatus.BAD_REQUEST,
            )
        with transaction.atomic():
            position, executor, error = _resolve_assignment(
                payload["position_id"],
                payload["executor_id"],
                allow_vacation=(
                    str(payload["position_id"]) == str(task.position_id)
                    and payload["executor_id"] == task.executor.slug
                ),
            )
            if error:
                return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
            task.position = position
            task.executor = executor
            updates["position"] = position
            updates["executor"] = executor

    if "project_id" in payload:
        project, error = _resolve_project(payload["project_id"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        updates["project"] = project

    if updates:
        for field, value in updates.items():
            setattr(task, field, value)
        task.save(update_fields=(*updates.keys(), "updated_at"))

    task = ProjectTask.objects.select_related("project", "position", "executor").get(pk=task.pk)
    return JsonResponse({"task": _serialize_task(task)})
