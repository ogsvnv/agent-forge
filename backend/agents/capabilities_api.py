"""Employee API discovery endpoint."""

from accounts.decorators import api_agent_token_required
from config.api_catalog import get_employee_api_operations
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@api_agent_token_required
@require_GET
def api_capabilities(request):
    """Return only the API operations available to the authenticated employee."""
    profile = request.agent_profile
    operations = get_employee_api_operations(profile)
    scopes = sorted({scope for item in operations for scope in item["scopes"]})
    return JsonResponse(
        {
            "api_version": "v1",
            "openapi_url": "/api/schema/",
            "docs_url": "/api/docs/",
            "employee": {
                "id": profile.slug,
                "name": profile.name,
                "role": profile.role,
            },
            "scopes": scopes,
            "authentication": {
                "header": "Authorization",
                "scheme": "Token",
                "format": "Token <token>",
            },
            "endpoints": operations,
        }
    )
