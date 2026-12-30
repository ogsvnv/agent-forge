"""Project API routes."""

from django.urls import path

from projects.api import project_detail, project_list
from projects.memory_api import (
    project_memory_detail,
    project_memory_list,
    project_memory_search,
)
from projects.tasks_api import task_detail, task_list, task_options
from projects.workflow_tasks_api import workflow_task_detail, workflow_task_list

urlpatterns = [
    path("projects/", project_list, name="projects-list"),
    path("projects/<uuid:project_id>/", project_detail, name="project-detail"),
    path(
        "projects/<uuid:project_id>/memory/",
        project_memory_list,
        name="project-memory-list",
    ),
    path(
        "projects/<uuid:project_id>/memory/search/",
        project_memory_search,
        name="project-memory-search",
    ),
    path(
        "projects/<uuid:project_id>/memory/<int:memory_id>/",
        project_memory_detail,
        name="project-memory-detail",
    ),
    path(
        "projects/<uuid:project_id>/workflow-tasks/",
        workflow_task_list,
        name="project-workflow-tasks",
    ),
    path(
        "projects/<uuid:project_id>/workflow-tasks/<uuid:task_id>/",
        workflow_task_detail,
        name="project-workflow-task-detail",
    ),
    path("tasks/options/", task_options, name="project-task-options"),
    path("tasks/", task_list, name="project-task-list"),
    path("tasks/<int:task_id>/", task_detail, name="project-task-detail"),
]
