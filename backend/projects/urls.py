"""Project API routes."""

from django.urls import path

from projects.api import project_detail, project_list

urlpatterns = [
    path("projects/", project_list, name="projects-list"),
    path("projects/<uuid:project_id>/", project_detail, name="project-detail"),
]
