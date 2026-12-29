"""URL routes for the private DSH Worker API."""

from django.urls import path

from workflows.worker_api import (
    worker_cleanup_candidates,
    worker_cleanup_complete,
    worker_event,
    worker_heartbeat,
    worker_project_credentials,
    worker_prompt,
    worker_task_event,
    worker_task_heartbeat,
)

urlpatterns = [
    path("steps/<uuid:step_id>/events/", worker_event, name="dsh-worker-event"),
    path("steps/<uuid:step_id>/heartbeat/", worker_heartbeat, name="dsh-worker-heartbeat"),
    path("steps/<uuid:step_id>/prompts/", worker_prompt, name="dsh-worker-prompt"),
    path("tasks/<uuid:task_id>/events/", worker_task_event, name="dsh-worker-task-event"),
    path(
        "tasks/<uuid:task_id>/heartbeat/",
        worker_task_heartbeat,
        name="dsh-worker-task-heartbeat",
    ),
    path(
        "projects/<uuid:project_id>/github-credentials/",
        worker_project_credentials,
        name="dsh-worker-project-github-credentials",
    ),
    path("cleanup/candidates/", worker_cleanup_candidates, name="dsh-worker-cleanup-candidates"),
    path("cleanup/complete/", worker_cleanup_complete, name="dsh-worker-cleanup-complete"),
]
