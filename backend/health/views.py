"""Health endpoint for the backend and its infrastructure dependencies."""

from http import HTTPStatus

import redis
from django.conf import settings
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def healthcheck(request):
    """Return readiness information for PostgreSQL and Redis."""
    components = {"database": False, "redis": False}

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        components["database"] = True
    except DatabaseError:
        pass

    try:
        with redis.Redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=1,
            socket_timeout=1,
        ) as client:
            components["redis"] = bool(client.ping())
    except redis.RedisError:
        pass

    is_healthy = all(components.values())
    return JsonResponse(
        {
            "status": "ok" if is_healthy else "degraded",
            "components": components,
        },
        status=HTTPStatus.OK if is_healthy else HTTPStatus.SERVICE_UNAVAILABLE,
    )
