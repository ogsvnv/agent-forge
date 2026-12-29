"""URL routes for the private DSH Worker API."""

from django.urls import path

from workflows.worker_api import (
    worker_cleanup_candidates,
    worker_cleanup_complete,
    worker_event,
    worker_heartbeat,
    worker_prompt,
)

urlpatterns = [
    path("steps/<uuid:step_id>/events/", worker_event, name="dsh-worker-event"),
    path("steps/<uuid:step_id>/heartbeat/", worker_heartbeat, name="dsh-worker-heartbeat"),
    path("steps/<uuid:step_id>/prompts/", worker_prompt, name="dsh-worker-prompt"),
    path("cleanup/candidates/", worker_cleanup_candidates, name="dsh-worker-cleanup-candidates"),
    path("cleanup/complete/", worker_cleanup_complete, name="dsh-worker-cleanup-complete"),
]
