"""HTTP URL configuration."""

from django.contrib import admin
from django.urls import include, path

from config.api_schema import openapi_schema, redoc_docs, swagger_docs

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", openapi_schema, name="api-schema"),
    path("api/docs/", swagger_docs, name="api-docs"),
    path("api/redoc/", redoc_docs, name="api-redoc"),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("health.urls")),
    path("api/v1/", include("agents.urls")),
    path("api/v1/", include("workflows.urls")),
    path("api/v1/", include("projects.urls")),
    path("api/internal/v1/worker/", include("workflows.internal_urls")),
]
