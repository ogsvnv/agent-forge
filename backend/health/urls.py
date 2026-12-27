"""Health API routes."""

from django.urls import path

from health.views import healthcheck

urlpatterns = [
    path("health/", healthcheck, name="health"),
]
