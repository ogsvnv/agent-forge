"""Read-only API projections for the project list and project details."""

from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from accounts.decorators import api_login_required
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
@require_GET
def project_list(request):
    """Return persisted projects and their aggregate progress."""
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
