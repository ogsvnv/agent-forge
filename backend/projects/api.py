"""Project list, creation, and detail API."""

import json
from http import HTTPStatus

from agents.models import AgentProfile
from django.db import transaction

from accounts.decorators import api_login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods
from workflows.orchestration import normalize_github_repository_url

from projects.models import Project


MAX_TEAM_MEMBERS = 100


def _resolve_team_members(raw: object, *, default_all: bool = False):
    """Validate project team slugs and return hired, active employee profiles."""
    if raw is None and default_all:
        return list(AgentProfile.objects.filter(is_hired=True, is_active=True)), None
    if not isinstance(raw, list) or not all(
        isinstance(slug, str) and slug.strip() for slug in raw
    ):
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
    team_members = project.team_members.filter(is_hired=True, is_active=True).order_by(
        "sort_order", "name"
    )
    return {
        "id": str(project.pk),
        "name": project.name,
        "description": project.description,
        "repository_url": project.repository_url,
        "default_branch": project.default_branch,
        "team_members": [
            {"id": agent.slug, "name": agent.name, "role": agent.role}
            for agent in team_members
        ],
        "status": project.status,
        "status_label": project.get_status_display(),
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


@api_login_required
@require_http_methods(["GET", "POST"])
def project_list(request):  # noqa: PLR0911
    """List projects or create one."""
    if request.method == "POST":
        try:
            payload = json.loads(request.body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = None

        if not isinstance(payload, dict):
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )

        fields = {
            "name": payload.get("name", ""),
            "description": payload.get("description", ""),
            "repository_url": payload.get("repository_url", ""),
            "default_branch": payload.get("default_branch", "main"),
        }
        for field, value in fields.items():
            if not isinstance(value, str):
                return JsonResponse(
                    {"detail": f"Поле {field} должно быть строкой."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            fields[field] = value.strip()

        if not fields["name"]:
            return JsonResponse(
                {"detail": "Укажите название проекта."},
                status=HTTPStatus.BAD_REQUEST,
            )
        if fields["repository_url"]:
            try:
                normalize_github_repository_url(fields["repository_url"])
            except ValueError as error:
                return JsonResponse({"detail": str(error)}, status=HTTPStatus.BAD_REQUEST)

        for field, max_length in (("name", 160), ("repository_url", 500), ("default_branch", 255)):
            if len(fields[field]) > max_length:
                return JsonResponse(
                    {"detail": f"Поле {field} не должно превышать {max_length} символов."},
                    status=HTTPStatus.BAD_REQUEST,
                )

        team_members, error = _resolve_team_members(
            payload.get("team_member_ids"),
            default_all="team_member_ids" not in payload,
        )
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

        with transaction.atomic():
            project = Project.objects.create(
                name=fields["name"],
                description=fields["description"],
                repository_url=fields["repository_url"],
                default_branch=fields["default_branch"] or "main",
            )
            project.team_members.set(team_members)
        return JsonResponse(
            {"project": _serialize_project(project)},
            status=HTTPStatus.CREATED,
        )

    projects = Project.objects.prefetch_related("team_members")
    return JsonResponse({"projects": [_serialize_project(project) for project in projects]})


@api_login_required
@require_http_methods(["GET", "PATCH"])
def project_detail(request, project_id):
    """Return one project or replace its assigned employee team."""
    project = get_object_or_404(
        Project.objects.prefetch_related("team_members"),
        pk=project_id,
    )
    if request.method == "PATCH":
        try:
            payload = json.loads(request.body or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = None
        if not isinstance(payload, dict) or "team_member_ids" not in payload:
            return JsonResponse(
                {"detail": "Передайте список team_member_ids."},
                status=HTTPStatus.BAD_REQUEST,
            )
        team_members, error = _resolve_team_members(payload["team_member_ids"])
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        with transaction.atomic():
            project.team_members.set(team_members)
            transaction.on_commit(_schedule_project_dispatch)

    project.refresh_from_db()
    return JsonResponse({"project": _serialize_project(project)})


def _schedule_project_dispatch() -> None:
    """Wake project workflows after the team membership changes."""
    from workflows.tasks import dispatch_project_workflows  # noqa: PLC0415

    dispatch_project_workflows.delay()
