"""Authenticated API for the employee directory and personal task lists."""

import json
from http import HTTPStatus

from accounts.decorators import api_login_required
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_http_methods

from agents.models import AgentProfile, AgentTask

MAX_TASK_TITLE_LENGTH = 160
MAX_TASK_DESCRIPTION_LENGTH = 5000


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
    task_count = (
        agent.task_count if hasattr(agent, "task_count") else agent.tasks.count()
    )
    payload = {
        "id": agent.slug,
        "name": agent.name,
        "initials": agent.initials,
        "role": agent.role,
        "duties": agent.duties,
        "avatar_url": agent.avatar_url,
        "tasks_count": task_count,
    }
    if include_tasks:
        payload["tasks"] = [_serialize_task(task) for task in agent.tasks.all()]
    return payload


@api_login_required
@require_GET
def agent_list(request):
    """Return all active AI employees and their task counts."""
    agents = AgentProfile.objects.filter(is_active=True).annotate(
        task_count=Count("tasks")
    )
    return JsonResponse({"agents": [_serialize_agent(agent) for agent in agents]})


@api_login_required
@require_GET
def agent_detail(request, agent_slug):
    """Return one employee profile together with its persisted tasks."""
    agent = get_object_or_404(
        AgentProfile.objects.prefetch_related("tasks"),
        slug=agent_slug,
        is_active=True,
    )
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
    if (
        len(title) > MAX_TASK_TITLE_LENGTH
        or len(description) > MAX_TASK_DESCRIPTION_LENGTH
    ):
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
