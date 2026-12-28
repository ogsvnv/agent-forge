"""Read-only API projection used by the live office and team chat."""

from accounts.decorators import api_login_required
from agents.models import AgentProfile
from django.db.models import Prefetch, Q
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from workflows.events import ACTIVE_STEP_STATUSES, EVENT_MESSAGES
from workflows.models import WorkflowEvent, WorkflowStep


def _serialize_agent(agent: AgentProfile) -> dict:
    step = agent.active_steps[0] if agent.active_steps else None
    if step is None:
        if agent.is_on_vacation:
            state, status, task = "idle", "В отпуске", "Новые задания не назначаются."
        else:
            state, status, task = "idle", "Свободен", "Ожидает назначения задачи."
    elif step.status == WorkflowStep.Status.REVIEW:
        state, status = "review", "На ревью"
        task = step.last_message or step.title
    elif step.status == WorkflowStep.Status.WAITING:
        state, status = "idle", "Ожидает подтверждения"
        task = step.last_message or step.title
    else:
        state = "working"
        status = "В очереди" if step.status == WorkflowStep.Status.QUEUED else "В работе"
        task = step.last_message or step.title

    if agent.is_on_vacation and step is not None:
        status = "Завершает задачу перед отпуском"

    avatar_url = agent.avatar.url if agent.avatar else agent.avatar_url
    return {
        "id": agent.slug,
        "name": agent.name,
        "initials": agent.initials,
        "role": agent.role,
        "position_workflow_key": (
            agent.position.workflow_key if agent.position_id else None
        ),
        "avatar_url": avatar_url,
        "is_hired": agent.is_hired,
        "is_on_vacation": agent.is_on_vacation,
        "state": state,
        "status": status,
        "task": task,
        "run_id": str(step.run_id) if step else None,
        "step_id": str(step.pk) if step else None,
    }


@api_login_required
@require_GET
def office_summary(request):
    """Return employee state and the latest persisted workflow events for the office chat."""
    active_steps = (
        WorkflowStep.objects.filter(status__in=ACTIVE_STEP_STATUSES)
        .select_related("run")
        .order_by("-updated_at", "-created_at")
    )
    profiles = (
        AgentProfile.objects.filter(is_active=True)
        .filter(Q(is_hired=True) | Q(slug="director"))
        .select_related("position")
        .prefetch_related(Prefetch("steps", queryset=active_steps, to_attr="active_steps"))
    )
    agents = [_serialize_agent(agent) for agent in profiles]

    working_count = sum(agent["state"] == "working" for agent in agents)
    review_count = sum(agent["state"] == "review" for agent in agents)
    source_labels = dict(WorkflowEvent.Source.choices)
    events = [
        {
            "id": str(event.pk),
            "agent": event.step.agent.name,
            "role": event.step.agent.role,
            "message": event.message or EVENT_MESSAGES.get(event.event_type, event.event_type),
            "run_title": event.step.run.title,
            "step_title": event.step.title,
            "event_type": event.event_type,
            "source": event.source,
            "source_label": source_labels.get(event.source, event.source),
            "created_at": event.created_at.isoformat(),
        }
        for event in WorkflowEvent.objects.filter(
            step__agent__is_hired=True,
            step__agent__is_active=True,
        ).select_related("step__agent", "step__run")[:50]
    ]

    return JsonResponse(
        {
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
