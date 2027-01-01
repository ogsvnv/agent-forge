"""OpenAPI schema and interactive API documentation views."""

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

from config.api_catalog import build_openapi_schema


@require_GET
def openapi_schema(request):
    """Return the current OpenAPI document."""
    return JsonResponse(build_openapi_schema())


@require_GET
def swagger_docs(request):
    """Render Swagger UI for the OpenAPI document."""
    return HttpResponse(
        """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Agent Forge API — Swagger UI</title>
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.onload = () => SwaggerUIBundle({
      url: "/api/schema/",
      dom_id: "#swagger-ui",
      deepLinking: true,
      displayRequestDuration: true
    });
  </script>
</body>
</html>"""
    )


@require_GET
def redoc_docs(request):
    """Render ReDoc for the OpenAPI document."""
    return HttpResponse(
        """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Agent Forge API — ReDoc</title>
  <style>body { margin: 0; padding: 0; }</style>
</head>
<body>
  <redoc spec-url="/api/schema/"></redoc>
  <script src="https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"></script>
</body>
</html>"""
    )
