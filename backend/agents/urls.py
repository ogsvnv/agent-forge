"""Employee directory and task API routes."""

from django.urls import path

from agents.api import (
    agent_detail,
    agent_list,
    agent_task_detail,
    agent_task_list,
    position_list,
)
from agents.capabilities_api import api_capabilities

urlpatterns = [
    path("capabilities/", api_capabilities, name="api-capabilities"),
    path("positions/", position_list, name="agent-positions"),
    path("agents/", agent_list, name="agents-list"),
    path("agents/<slug:agent_slug>/", agent_detail, name="agent-detail"),
    path("agents/<slug:agent_slug>/tasks/", agent_task_list, name="agent-task-list"),
    path(
        "agents/<slug:agent_slug>/tasks/<int:task_id>/",
        agent_task_detail,
        name="agent-task-detail",
    ),
]
