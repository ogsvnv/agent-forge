"""URL routes for the private DSH Worker API."""

from django.urls import path

from workflows.worker_api import worker_event, worker_heartbeat

urlpatterns = [
    path("steps/<uuid:step_id>/events/", worker_event, name="dsh-worker-event"),
    path("steps/<uuid:step_id>/heartbeat/", worker_heartbeat, name="dsh-worker-heartbeat"),
]
