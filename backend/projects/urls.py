"""Project API routes."""

from django.urls import path

from projects.api import project_detail, project_list
from projects.tasks_api import task_detail, task_list, task_options

urlpatterns = [
    path("projects/", project_list, name="projects-list"),
    path("projects/<uuid:project_id>/", project_detail, name="project-detail"),
    path("tasks/options/", task_options, name="project-task-options"),
    path("tasks/", task_list, name="project-task-list"),
    path("tasks/<int:task_id>/", task_detail, name="project-task-detail"),
]
