"""Project list, creation, and detail API."""

import json
from http import HTTPStatus

from accounts.decorators import api_login_required
from agents.models import AgentProfile
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from workflows.models import WorkflowStep, WorkflowTask
from workflows.orchestration import create_task_workflow, normalize_github_repository_url

from projects.models import Project, ProjectTask

MAX_SSH_PRIVATE_KEY_LENGTH = 8192
MAX_GITHUB_TOKEN_LENGTH = 255
MAX_TEAM_MEMBERS = 100
MAX_PROJECT_TEXT_LENGTH = 20000


def _resolve_team_members(raw: object, *, default_all: bool = False):
    """Validate project team slugs and return hired, active employee profiles."""
    if raw is None and default_all:
        return list(AgentProfile.objects.filter(is_hired=True, is_active=True)), None
    if not isinstance(raw, list) or not all(isinstance(slug, str) and slug.strip() for slug in raw):
        return None, "Поле team_member_ids должно быть списком идентификаторов сотрудников."
    slugs = list(dict.fromkeys(slug.strip() for slug in raw))
    if len(slugs) > MAX_TEAM_MEMBERS:
        return None, f"В команду можно добавить не более {MAX_TEAM_MEMBERS} сотрудников."
    employees = list(
        AgentProfile.objects.filter(
            slug__in=slugs,
            is_hired=True,
            is_active=True,
        ).order_by("sort_order", "name")
    )
    if len(employees) != len(slugs):
        return None, "Один или несколько сотрудников не найдены, не наняты или отключены."
    return employees, None


def _serialize_project(project: Project) -> dict:
    """Public representation. GitHub credentials are write-only by design."""
    team_members = project.team_members.filter(is_hired=True, is_active=True).order_by(
        "sort_order", "name"
    )
    return {
        "id": str(project.pk),
        "name": project.name,
        "project_type": project.project_type,
        "project_type_label": project.get_project_type_display(),
        "description": project.description,
        "direction": project.direction,
        "goal": project.goal,
        "expected_result": project.expected_result,
        "success_criteria": project.success_criteria,
        "initial_context": project.initial_context,
        "constraints": project.constraints,
        "reference_materials": project.reference_materials,
        "instructions": project.instructions,
        "repository_url": project.repository_url,
        "default_branch": project.default_branch,
        "team_members": [
            {"id": agent.slug, "name": agent.name, "role": agent.role} for agent in team_members
        ],
        "status": project.status,
        "status_label": project.get_status_display(),
        "has_github_ssh_key": bool(project.github_ssh_private_key.strip()),
        "has_github_token": bool(project.github_token.strip()),
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


def _read_json(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _string_field(payload: dict, field: str, default: str = ""):
    """Return the stripped string value, or None when the type is wrong."""
    value = payload.get(field, default)
    if not isinstance(value, str):
        return None
    return value.strip()


def _validate_common_fields(fields: dict):  # noqa: PLR0911
    """Validate shared fields; return an error detail string or None."""
    if "name" in fields and not fields["name"]:
        return "Укажите название проекта."
    if fields.get("repository_url"):
        try:
            normalize_github_repository_url(fields["repository_url"])
        except ValueError as error:
            return str(error)
    if "project_type" in fields and fields["project_type"] not in Project.Type.values:
        return "Недопустимый тип проекта."
    for field, max_length in (
        ("name", 160),
        ("direction", 120),
        ("repository_url", 500),
        ("default_branch", 255),
        ("github_token", MAX_GITHUB_TOKEN_LENGTH),
        ("description", MAX_PROJECT_TEXT_LENGTH),
        ("goal", MAX_PROJECT_TEXT_LENGTH),
        ("expected_result", MAX_PROJECT_TEXT_LENGTH),
        ("success_criteria", MAX_PROJECT_TEXT_LENGTH),
        ("initial_context", MAX_PROJECT_TEXT_LENGTH),
        ("constraints", MAX_PROJECT_TEXT_LENGTH),
        ("reference_materials", MAX_PROJECT_TEXT_LENGTH),
        ("instructions", MAX_PROJECT_TEXT_LENGTH),
    ):
        if field in fields and len(fields[field]) > max_length:
            return f"Поле {field} не должно превышать {max_length} символов."
    if (
        "github_ssh_private_key" in fields
        and len(fields["github_ssh_private_key"]) > MAX_SSH_PRIVATE_KEY_LENGTH
    ):
        return (
            f"Поле github_ssh_private_key не должно превышать "
            f"{MAX_SSH_PRIVATE_KEY_LENGTH} символов."
        )
    if "status" in fields and fields["status"] not in Project.Status.values:
        return "Недопустимый статус проекта."
    return None


def _read_credential_fields(payload: dict, fields: dict, required: bool) -> str | None:
    """Validate credential fields into `fields`; return an error detail or None.

    When `required` is False (PATCH), absent keys leave the stored value alone,
    while a present empty string clears it.
    """
    for field in ("github_ssh_private_key", "github_token"):
        if field not in payload:
            if required:
                fields[field] = ""
            continue
        value = payload[field]
        if not isinstance(value, str):
            return f"Поле {field} должно быть строкой."
        fields[field] = value.strip()
    return None


@api_login_required
@require_http_methods(["GET", "POST"])
def project_list(request):  # noqa: PLR0911, PLR0912
    """List projects or create one."""
    if request.method == "POST":
        payload = _read_json(request)
        if payload is None:
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )

        fields = {}
        for field, default in (
            ("project_type", Project.Type.GITHUB),
            ("name", ""),
            ("description", ""),
            ("direction", ""),
            ("goal", ""),
            ("expected_result", ""),
            ("success_criteria", ""),
            ("initial_context", ""),
            ("constraints", ""),
            ("reference_materials", ""),
            ("instructions", ""),
            ("repository_url", ""),
            ("default_branch", "main"),
        ):
            value = _string_field(payload, field, default)
            if value is None:
                return JsonResponse(
                    {"detail": f"Поле {field} должно быть строкой."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            fields[field] = value
        error = _read_credential_fields(payload, fields, required=True)
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        error = _validate_common_fields(fields)
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        startup_mode = payload.get("startup_mode", "manual")
        if startup_mode not in ("auto", "manual"):
            return JsonResponse(
                {"detail": "startup_mode должен быть auto или manual."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if startup_mode == "auto" and fields["project_type"] != Project.Type.UNIVERSAL:
            return JsonResponse(
                {"detail": "Автозапуск доступен только для универсальных проектов."},
                status=HTTPStatus.BAD_REQUEST,
            )
        responsible_employee_id = payload.get("responsible_employee_id")
        if startup_mode == "auto" and (
            not isinstance(responsible_employee_id, str) or not responsible_employee_id.strip()
        ):
            return JsonResponse(
                {"detail": "Выберите сотрудника, ответственного за начало проекта."},
                status=HTTPStatus.BAD_REQUEST,
            )

        if fields["project_type"] == Project.Type.UNIVERSAL:
            if not fields["goal"]:
                return JsonResponse(
                    {"detail": "Укажите цель универсального проекта."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            if not fields["expected_result"]:
                return JsonResponse(
                    {"detail": "Укажите ожидаемый результат универсального проекта."},
                    status=HTTPStatus.BAD_REQUEST,
                )

        team_members, error = _resolve_team_members(
            payload.get("team_member_ids"),
            default_all="team_member_ids" not in payload,
        )
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

        try:
            with transaction.atomic():
                startup_agent = None
                if startup_mode == "auto":
                    startup_agent = (
                        AgentProfile.objects.select_for_update()
                        .select_related("position")
                        .filter(
                            slug=responsible_employee_id.strip(),
                            is_hired=True,
                            is_active=True,
                            is_on_vacation=False,
                            position__isnull=False,
                            api_access_enabled=True,
                            user__isnull=False,
                            user__is_active=True,
                        )
                        .exclude(chat_api_token="")
                        .first()
                    )
                    if startup_agent is None:
                        return JsonResponse(
                            {
                                "detail": (
                                    "Сотрудник должен быть нанят, не находиться в отпуске, "
                                    "иметь должность и включённый API-доступ."
                                )
                            },
                            status=HTTPStatus.BAD_REQUEST,
                        )

                    active_step_statuses = (
                        WorkflowStep.Status.QUEUED,
                        WorkflowStep.Status.RUNNING,
                        WorkflowStep.Status.REVIEW,
                        WorkflowStep.Status.WAITING,
                    )
                    active_task_statuses = (
                        WorkflowTask.Status.QUEUED,
                        WorkflowTask.Status.RUNNING,
                        WorkflowTask.Status.REVIEW,
                        WorkflowTask.Status.WAITING,
                    )
                    if (
                        WorkflowStep.objects.filter(
                            agent=startup_agent,
                            status__in=active_step_statuses,
                        ).exists()
                        or WorkflowTask.objects.filter(
                            agent=startup_agent,
                            status__in=active_task_statuses,
                        ).exists()
                        or ProjectTask.objects.filter(
                            executor=startup_agent,
                            status=ProjectTask.Status.PENDING,
                            workflow_step__isnull=True,
                        ).exists()
                    ):
                        return JsonResponse(
                            {"detail": "Выбранный сотрудник уже выполняет другую задачу."},
                            status=HTTPStatus.CONFLICT,
                        )

                    if all(member.pk != startup_agent.pk for member in team_members):
                        if len(team_members) >= MAX_TEAM_MEMBERS:
                            return JsonResponse(
                                {
                                    "detail": (
                                        f"В команду можно добавить не более "
                                        f"{MAX_TEAM_MEMBERS} сотрудников."
                                    )
                                },
                                status=HTTPStatus.BAD_REQUEST,
                            )
                        team_members.append(startup_agent)

                project = Project.objects.create(
                    name=fields["name"],
                    project_type=fields["project_type"],
                    description=fields["description"],
                    direction=fields["direction"],
                    goal=fields["goal"],
                    expected_result=fields["expected_result"],
                    success_criteria=fields["success_criteria"],
                    initial_context=fields["initial_context"],
                    constraints=fields["constraints"],
                    reference_materials=fields["reference_materials"],
                    instructions=fields["instructions"],
                    repository_url=fields["repository_url"],
                    default_branch=fields["default_branch"] or "main",
                    github_ssh_private_key=fields["github_ssh_private_key"],
                    github_token=fields["github_token"],
                )
                project.team_members.set(team_members)

                startup_task = None
                if startup_agent is not None:
                    startup_task = ProjectTask.objects.create(
                        project=project,
                        title=f"Начать работу над проектом: {project.name}"[:160],
                        description=(
                            "Ты отвечаешь за начало работы над проектом. Изучи весь переданный "
                            "контекст: цель, ожидаемый результат, критерии успеха, исходную "
                            "информацию, ограничения, материалы и инструкции. Самостоятельно "
                            "определи необходимые действия, сформируй план и создай следующие "
                            "задачи для подходящих сотрудников команды через API Agent Forge. "
                            "Формулируй конкретный результат каждой задачи. Не используй "
                            "фиксированный заранее pipeline: структуру работы определяй "
                            "самостоятельно в рамках цели и ограничений проекта. Если для "
                            "продолжения требуется решение человека, зафиксируй блокер и запроси "
                            "уточнение."
                        ),
                        position=startup_agent.position,
                        executor=startup_agent,
                    )
                    create_task_workflow(startup_task)
                    transaction.on_commit(_schedule_project_dispatch, robust=True)
        except IntegrityError:
            return JsonResponse(
                {"detail": "Выбранный сотрудник уже получил другую активную задачу."},
                status=HTTPStatus.CONFLICT,
            )

        response_payload = {"project": _serialize_project(project)}
        if startup_task is not None:
            response_payload["startup_task"] = {
                "id": startup_task.pk,
                "title": startup_task.title,
                "executor_id": startup_agent.slug,
            }
        return JsonResponse(response_payload, status=HTTPStatus.CREATED)

    projects = Project.objects.prefetch_related("team_members")
    return JsonResponse({"projects": [_serialize_project(project) for project in projects]})


@api_login_required
@require_http_methods(["GET", "PATCH"])
def project_detail(request, project_id):  # noqa: PLR0911
    """Return one project or apply a partial update (fields, credentials, team)."""
    project = get_object_or_404(
        Project.objects.prefetch_related("team_members"),
        pk=project_id,
    )
    if request.method == "GET":
        return JsonResponse({"project": _serialize_project(project)})

    payload = _read_json(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."},
            status=HTTPStatus.BAD_REQUEST,
        )

    fields = {}
    for field in (
        "name",
        "description",
        "direction",
        "goal",
        "expected_result",
        "success_criteria",
        "initial_context",
        "constraints",
        "reference_materials",
        "instructions",
        "repository_url",
        "default_branch",
        "status",
    ):
        if field not in payload:
            continue
        value = _string_field(payload, field)
        if value is None:
            return JsonResponse(
                {"detail": f"Поле {field} должно быть строкой."},
                status=HTTPStatus.BAD_REQUEST,
            )
        fields[field] = value
    error = _read_credential_fields(payload, fields, required=False)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    error = _validate_common_fields(fields)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

    team_members = None
    if "team_member_ids" in payload:
        team_members, error = _resolve_team_members(payload["team_member_ids"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

    with transaction.atomic():
        for field, value in fields.items():
            setattr(project, field, value)
        if fields.get("default_branch") == "":
            project.default_branch = "main"
        project.save()
        if team_members is not None:
            project.team_members.set(team_members)
            transaction.on_commit(_schedule_project_dispatch)

    project.refresh_from_db()
    return JsonResponse({"project": _serialize_project(project)})


def _schedule_project_dispatch() -> None:
    """Wake project workflows after the team membership changes."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    dispatch_project_workflows.delay()
