"""HTTP URL configuration."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("health.urls")),
    path("api/v1/", include("agents.urls")),
    path("api/v1/", include("workflows.urls")),
    path("api/v1/", include("projects.urls")),
    path("api/internal/v1/worker/", include("workflows.internal_urls")),
]
