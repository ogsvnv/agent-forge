"""Project list, creation, and detail API."""

import json
from http import HTTPStatus

from accounts.decorators import api_login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods
from workflows.orchestration import normalize_github_repository_url

from projects.models import Project


def _serialize_project(project: Project) -> dict:
    return {
        "id": str(project.pk),
        "name": project.name,
        "description": project.description,
        "repository_url": project.repository_url,
        "default_branch": project.default_branch,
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

        project = Project.objects.create(
            name=fields["name"],
            description=fields["description"],
            repository_url=fields["repository_url"],
            default_branch=fields["default_branch"] or "main",
        )
        return JsonResponse(
            {"project": _serialize_project(project)},
            status=HTTPStatus.CREATED,
        )

    projects = Project.objects.all()
    return JsonResponse({"projects": [_serialize_project(project) for project in projects]})


@api_login_required
@require_GET
def project_detail(request, project_id):
    """Return one project."""
    project = get_object_or_404(Project.objects.all(), pk=project_id)
    return JsonResponse({"project": _serialize_project(project)})
