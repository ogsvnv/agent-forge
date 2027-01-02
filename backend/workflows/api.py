"""Read-only API projection used by the live office and team chat."""

from accounts.decorators import api_login_required
from agents.models import AgentProfile
from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET
from projects.models import Project

from workflows.events import ACTIVE_STEP_STATUSES, EVENT_MESSAGES
from workflows.models import ChatMessage, WorkflowEvent, WorkflowStep, WorkflowTask


def _assignment_display(status: str, message: str, title: str) -> tuple[str, str, str]:
    """Map persisted workflow status to the employee card presentation."""
    task = message or title
    if status == WorkflowStep.Status.REVIEW:
        return "review", "На ревью", task
    if status == WorkflowStep.Status.WAITING:
        return "idle", "Ожидает подтверждения", task
    return "working", "В очереди" if status == WorkflowStep.Status.QUEUED else "В работе", task


def _serialize_agent(agent: AgentProfile, project: Project | None = None) -> dict:
    step = agent.active_steps[0] if agent.active_steps else None
    workflow_task = agent.active_workflow_tasks[0] if agent.active_workflow_tasks else None
    use_workflow_task = workflow_task is not None and (
        step is None or workflow_task.updated_at > step.updated_at
    )

    if use_workflow_task:
        state, status, task = _assignment_display(
            workflow_task.status,
            workflow_task.last_message,
            workflow_task.title,
        )
        current_project_id = workflow_task.project_id
        run_id = workflow_task.run_id
        step_id = None
    elif step is not None:
        state, status, task = _assignment_display(
            step.status,
            step.last_message,
            step.title,
        )
        current_project_id = step.run.project_id or (step.task.project_id if step.task_id else None)
        run_id = step.run_id
        step_id = step.pk
    else:
        state, status, task = (
            ("idle", "В отпуске", "Новые задания не назначаются.")
            if agent.is_on_vacation
            else ("idle", "Свободен", "Ожидает назначения задачи.")
        )
        current_project_id = None
        run_id = None
        step_id = None

    has_active_assignment = step is not None or workflow_task is not None
    if project is not None and has_active_assignment and current_project_id != project.pk:
        status = "Занят другой задачей"
        task = "Сотрудник выполняет задачу вне выбранного проекта."

    if agent.is_on_vacation and has_active_assignment:
        status = "Завершает задачу перед отпуском"

    avatar_url = agent.avatar.url if agent.avatar else agent.avatar_url
    return {
        "id": agent.slug,
        "name": agent.name,
        "initials": agent.initials,
        "role": agent.role,
        "position_workflow_key": (agent.position.workflow_key if agent.position_id else None),
        "avatar_url": avatar_url,
        "is_hired": agent.is_hired,
        "is_on_vacation": agent.is_on_vacation,
        "state": state,
        "status": status,
        "task": task,
        "run_id": str(run_id) if run_id else None,
        "step_id": str(step_id) if step_id else None,
        "workflow_task_id": str(workflow_task.pk) if use_workflow_task else None,
    }


@api_login_required
@require_GET
def office_summary(request):
    """Return the selected project's team, employee state, and project events."""
    projects = list(Project.objects.order_by("-updated_at", "-created_at"))
    requested_project_id = request.GET.get("project_id")
    if requested_project_id:
        project = get_object_or_404(Project, pk=requested_project_id)
    else:
        project = projects[0] if projects else None

    active_steps = (
        WorkflowStep.objects.filter(status__in=ACTIVE_STEP_STATUSES)
        .select_related("run", "task")
        .order_by("-updated_at", "-created_at")
    )
    active_workflow_tasks = WorkflowTask.objects.filter(status__in=ACTIVE_STEP_STATUSES).order_by(
        "-updated_at", "-created_at"
    )
    if project is not None:
        profiles = project.team_members.filter(is_active=True, is_hired=True)
    else:
        profiles = AgentProfile.objects.filter(is_active=True).filter(
            Q(is_hired=True) | Q(slug="director")
        )
    profiles = (
        profiles.select_related("position")
        .prefetch_related(
            Prefetch("steps", queryset=active_steps, to_attr="active_steps"),
            Prefetch(
                "workflow_tasks",
                queryset=active_workflow_tasks,
                to_attr="active_workflow_tasks",
            ),
        )
        .order_by("sort_order", "name")
    )
    agents = [_serialize_agent(agent, project) for agent in profiles]

    working_count = sum(agent["state"] == "working" for agent in agents)
    review_count = sum(agent["state"] == "review" for agent in agents)
    source_labels = dict(WorkflowEvent.Source.choices)
    event_query = WorkflowEvent.objects.filter(
        Q(step__agent__is_hired=True, step__agent__is_active=True)
        | Q(task__agent__is_hired=True, task__agent__is_active=True)
    )
    if project is not None:
        event_query = event_query.filter(
            Q(step__run__project=project)
            | Q(step__task__project=project)
            | Q(task__project=project)
        )
    events = []
    for event in event_query.select_related(
        "step__agent",
        "step__run",
        "step__task__project",
        "task__agent",
        "task__project",
        "task__run",
    )[:50]:
        agent = event.step.agent if event.step_id else event.task.agent if event.task_id else None
        if agent is None:
            continue
        run_title = (
            event.step.run.title
            if event.step_id and event.step.run_id
            else event.task.run.title
            if event.task_id and event.task.run_id
            else project.name
            if project is not None
            else "Задача сотрудника"
        )
        step_title = event.step.title if event.step_id else event.task.title
        events.append(
            {
                "id": str(event.pk),
                "agent": agent.name,
                "role": agent.role,
                "message": event.message or EVENT_MESSAGES.get(event.event_type, event.event_type),
                "run_title": run_title,
                "step_title": step_title,
                "event_type": event.event_type,
                "source": event.source,
                "source_label": source_labels.get(event.source, event.source),
                "created_at": event.created_at.isoformat(),
            }
        )

    # Agent-authored chat messages (POST /api/v1/chat/messages/) belong in
    # the same feed as workflow events; merge and order newest first.
    agent_profiles = {
        profile.user_id: profile
        for profile in AgentProfile.objects.filter(
            is_hired=True, is_active=True, user__isnull=False
        ).only("user_id", "name", "role")
    }
    for chat_message in ChatMessage.objects.select_related("author").order_by("-created_at")[:50]:
        profile = agent_profiles.get(chat_message.author_id)
        if profile is None:
            continue
        events.append(
            {
                "id": f"chat-{chat_message.pk}",
                "agent": profile.name,
                "role": profile.role,
                "message": chat_message.text,
                "run_title": project.name if project is not None else "Чат команды",
                "step_title": "Сообщение в чат",
                "event_type": "chat.message",
                "source": "chat",
                "source_label": "Чат",
                "created_at": chat_message.created_at.isoformat(),
            }
        )
    events.sort(key=lambda item: item["created_at"], reverse=True)
    events = events[:50]

    return JsonResponse(
        {
            "projects": [{"id": str(item.pk), "name": item.name} for item in projects],
            "selected_project": (
                {"id": str(project.pk), "name": project.name} if project is not None else None
            ),
            "agents": agents,
            "events": events,
            "counts": {
                "total": len(agents),
                "working": working_count,
                "review": review_count,
                "idle": len(agents) - working_count - review_count,
            },
        }
    )
