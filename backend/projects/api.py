"""Project list, creation, and detail API."""

import json
from http import HTTPStatus

from accounts.decorators import api_login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods
from workflows.orchestration import normalize_github_repository_url

from projects.models import Project, ProjectStage


def _serialize_project(project: Project, *, include_stages: bool = False) -> dict:
    stages = list(project.stages.all())
    completed_stages = sum(stage.status == ProjectStage.Status.COMPLETED for stage in stages)
    payload = {
        "id": str(project.pk),
        "name": project.name,
        "description": project.description,
        "repository_url": project.repository_url,
        "default_branch": project.default_branch,
        "status": project.status,
        "status_label": project.get_status_display(),
        "stages_total": len(stages),
        "stages_completed": completed_stages,
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }
    if include_stages:
        payload["stages"] = [
            {
                "id": str(stage.pk),
                "number": stage.number,
                "title": stage.title,
                "description": stage.description,
                "status": stage.status,
                "status_label": stage.get_status_display(),
                "responsible_agent": (
                    {
                        "name": stage.responsible_agent.name,
                        "role": stage.responsible_agent.role,
                        "slug": stage.responsible_agent.slug,
                    }
                    if stage.responsible_agent
                    else None
                ),
                "last_message": stage.last_message,
                "started_at": stage.started_at.isoformat() if stage.started_at else None,
                "finished_at": stage.finished_at.isoformat() if stage.finished_at else None,
            }
            for stage in stages
        ]
    return payload


@api_login_required
@require_http_methods(["GET", "POST"])
def project_list(request):  # noqa: PLR0911
    """List projects or create one with its default lifecycle stages."""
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
        if not fields["repository_url"]:
            return JsonResponse(
                {
                    "detail": (
                        "Укажите GitHub repository: он необходим для запуска "
                        "AI-сотрудников."
                    )
                },
                status=HTTPStatus.BAD_REQUEST,
            )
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
        project = Project.objects.prefetch_related("stages__responsible_agent").get(pk=project.pk)
        return JsonResponse(
            {"project": _serialize_project(project, include_stages=True)},
            status=HTTPStatus.CREATED,
        )

    projects = Project.objects.prefetch_related("stages__responsible_agent").all()
    return JsonResponse({"projects": [_serialize_project(project) for project in projects]})


@api_login_required
@require_GET
def project_detail(request, project_id):
    """Return one project together with its eight persisted stages."""
    project = get_object_or_404(
        Project.objects.prefetch_related("stages__responsible_agent"),
        pk=project_id,
    )
    return JsonResponse({"project": _serialize_project(project, include_stages=True)})
