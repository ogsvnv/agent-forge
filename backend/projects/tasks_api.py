"""API for company-wide project tasks and their assignment options."""

import json
import logging
from http import HTTPStatus
from uuid import UUID

from accounts.decorators import api_chat_authorization_required, api_login_required
from agents.models import AgentPosition, AgentProfile
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import EmptyPage, Paginator
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_http_methods
from workflows.models import WorkflowStep

from projects.models import Project, ProjectTask

logger = logging.getLogger(__name__)
ACTIVE_WORKFLOW_STEP_STATUSES = {"queued", "running", "review", "waiting"}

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
    "scheduled_at",
}


def _schedule_task_dispatch() -> None:
    """Wake the workflow dispatcher after a task and its step are committed."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    try:
        dispatch_project_workflows.delay()
    except Exception:
        logger.exception("Unable to schedule DSH dispatch after task creation")


def _parse_payload(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _get_workflow_step(task: ProjectTask):
    """Return the optional workflow step linked to a task."""
    try:
        return task.workflow_step
    except ObjectDoesNotExist:
        return None


def _serialize_task(task: ProjectTask, *, include_events: bool = False) -> dict:
    workflow_step = _get_workflow_step(task)
    workflow_step_data = None
    if workflow_step:
        workflow_step_data = {
            "id": str(workflow_step.pk),
            "status": workflow_step.status,
            "last_message": workflow_step.last_message,
            "result": workflow_step.result,
            "started_at": (
                workflow_step.started_at.isoformat() if workflow_step.started_at else None
            ),
            "finished_at": (
                workflow_step.finished_at.isoformat() if workflow_step.finished_at else None
            ),
        }
        if include_events:
            workflow_events = workflow_step.events.order_by("-created_at")[:100]
            workflow_step_data["events"] = [
                {
                    "id": str(event.pk),
                    "source": event.source,
                    "event_type": event.event_type,
                    "message": event.message,
                    "created_at": event.created_at.isoformat(),
                }
                for event in workflow_events
            ]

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
        "scheduled_at": task.scheduled_at.isoformat() if task.scheduled_at else None,
        "workflow_step": workflow_step_data,
        "created_at": task.created_at.isoformat(),
        "updated_at": task.updated_at.isoformat(),
    }


def _resolve_assignment(position_value, executor_value, *, project=None, allow_vacation=False):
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
    if project is not None:
        executor_query = executor_query.filter(projects=project)
    if not allow_vacation:
        executor_query = executor_query.filter(is_on_vacation=False)
    executor = executor_query.first()
    if executor is None:
        message = (
            "Исполнитель не найден, не нанят, не входит в команду проекта, "
            "находится в отпуске или не занимает выбранную должность."
            if project is not None
            else "Исполнитель не найден, не нанят, находится в отпуске "
            "или не занимает выбранную должность."
        )
        return None, None, message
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


def _parse_scheduled_at(value):
    """Parse an optional ISO 8601 scheduled start time (timezone-aware, future).

    Returns ``(datetime_or_None, error_or_None)``. ``None`` and ``""`` clear
    the schedule (immediate execution).
    """
    if value in (None, ""):
        return None, None
    if not isinstance(value, str):
        return None, "Время запуска должно быть строкой в формате ISO 8601 с часовым поясом."
    parsed = parse_datetime(value)
    if parsed is None or timezone.is_naive(parsed):
        return None, "Время запуска должно быть строкой в формате ISO 8601 с часовым поясом."
    if parsed <= timezone.now():
        return None, "Время запуска должно быть в будущем."
    return parsed, None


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


def _list_tasks(request):
    """Return company-wide tasks with optional status filtering and pagination."""
    tasks = ProjectTask.objects.select_related("project", "position", "executor").all()
    status = request.GET.get("status")
    if status is not None:
        if status not in ProjectTask.Status.values:
            return JsonResponse(
                {"detail": "Неизвестный статус задачи."},
                status=HTTPStatus.BAD_REQUEST,
            )
        tasks = tasks.filter(status=status)

    if "page" not in request.GET and "page_size" not in request.GET:
        return JsonResponse({"tasks": [_serialize_task(task) for task in tasks]})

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


@api_chat_authorization_required
@require_GET
def task_options(request):
    """Return assignable employees grouped by position and available projects."""
    employees = AgentProfile.objects.filter(
        is_hired=True,
        is_active=True,
        position__isnull=False,
    )
    if request.GET.get("project_id"):
        project, error = _resolve_project(request.GET["project_id"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        employees = employees.filter(projects=project)
    employees = employees.select_related("position").order_by(
        "position__name", "sort_order", "name"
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


@api_chat_authorization_required
@require_http_methods(["GET", "POST"])
def task_list(request):  # noqa: PLR0911
    """List project tasks or create a task with a required position and executor."""
    if request.method == "GET":
        return _list_tasks(request)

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
    scheduled_at, error = _parse_scheduled_at(payload.get("scheduled_at"))
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

    try:
        with transaction.atomic():
            project, error = _resolve_project(payload.get("project_id"))
            if error:
                return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
            position, executor, error = _resolve_assignment(
                payload.get("position_id"),
                payload.get("executor_id"),
                project=project,
            )
            if error:
                return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

            task = ProjectTask.objects.create(
                title=title,
                description=description,
                project=project,
                position=position,
                executor=executor,
                scheduled_at=scheduled_at,
            )
            from workflows.orchestration import create_task_workflow  # noqa: PLC0415

            create_task_workflow(task)
            transaction.on_commit(_schedule_task_dispatch)
    except IntegrityError:
        return JsonResponse(
            {"detail": "Исполнитель уже выполняет другую задачу или этап workflow."},
            status=HTTPStatus.CONFLICT,
        )
    except ValueError as error:
        return JsonResponse({"detail": str(error)}, status=HTTPStatus.BAD_REQUEST)

    task = ProjectTask.objects.select_related(
        "project", "position", "executor", "workflow_step"
    ).get(pk=task.pk)
    return JsonResponse({"task": _serialize_task(task)}, status=HTTPStatus.CREATED)


@api_login_required
@transaction.atomic
@require_http_methods(["GET", "PATCH", "DELETE"])
def task_detail(request, task_id):  # noqa: PLR0911, PLR0912, PLR0915
    """Update or delete a company-wide project task."""
    task = get_object_or_404(
        ProjectTask.objects.select_related("project", "position", "executor", "workflow_step"),
        pk=task_id,
    )
    workflow_step = _get_workflow_step(task)
    if request.method == "GET":
        return JsonResponse({"task": _serialize_task(task, include_events=True)})

    if request.method == "DELETE":
        if workflow_step and workflow_step.status in ACTIVE_WORKFLOW_STEP_STATUSES:
            return JsonResponse(
                {"detail": "Нельзя удалить задачу, пока её выполняет DSH."},
                status=HTTPStatus.CONFLICT,
            )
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
    if (
        set(payload) == {"scheduled_at"}
        and workflow_step is not None
        and workflow_step.status == WorkflowStep.Status.QUEUED
    ):
        scheduled_at, error = _parse_scheduled_at(payload["scheduled_at"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        task.scheduled_at = scheduled_at
        task.save(update_fields=("scheduled_at", "updated_at"))
        task = ProjectTask.objects.select_related(
            "project", "position", "executor", "workflow_step"
        ).get(pk=task.pk)
        return JsonResponse({"task": _serialize_task(task)})
    if workflow_step and workflow_step.status in ACTIVE_WORKFLOW_STEP_STATUSES:
        return JsonResponse(
            {"detail": "Задача уже передана DSH; её нельзя изменять до завершения выполнения."},
            status=HTTPStatus.CONFLICT,
        )
    if workflow_step and "status" in payload:
        return JsonResponse(
            {"detail": "Статус связанной задачи устанавливается по событиям DSH."},
            status=HTTPStatus.CONFLICT,
        )
    if workflow_step and {"position_id", "executor_id"}.intersection(payload):
        return JsonResponse(
            {"detail": "Исполнитель зафиксирован в истории выполнения задачи."},
            status=HTTPStatus.CONFLICT,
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

    if "scheduled_at" in payload:
        scheduled_at, error = _parse_scheduled_at(payload["scheduled_at"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        updates["scheduled_at"] = scheduled_at

    assignment_fields = {"position_id", "executor_id"}
    if assignment_fields.intersection(payload) and not assignment_fields.issubset(payload):
        return JsonResponse(
            {"detail": "Для смены исполнителя укажите должность и исполнителя."},
            status=HTTPStatus.BAD_REQUEST,
        )

    target_project = task.project
    if "project_id" in payload:
        target_project, error = _resolve_project(payload["project_id"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        updates["project"] = target_project

    if assignment_fields.intersection(payload):
        position, executor, error = _resolve_assignment(
            payload["position_id"],
            payload["executor_id"],
            project=target_project,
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
    elif (
        "project_id" in payload
        and target_project is not None
        and not target_project.team_members.filter(pk=task.executor_id).exists()
    ):
        return JsonResponse(
            {"detail": "Текущий исполнитель не входит в команду выбранного проекта."},
            status=HTTPStatus.BAD_REQUEST,
        )

    if updates:
        for field, value in updates.items():
            setattr(task, field, value)
        task.save(update_fields=(*updates.keys(), "updated_at"))

    task = ProjectTask.objects.select_related(
        "project", "position", "executor", "workflow_step"
    ).get(pk=task.pk)
    return JsonResponse({"task": _serialize_task(task)})
