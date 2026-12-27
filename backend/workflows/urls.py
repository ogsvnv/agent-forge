"""Workflow and office API routes."""

from django.urls import path

from workflows.api import office_summary

urlpatterns = [
    path("office/", office_summary, name="office-summary"),
]
