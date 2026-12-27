"""Audit successful state-changing requests without storing request bodies."""

from django.db import DatabaseError

from accounts.models import AuditLog


class AuditMiddleware:
    """Record authenticated writes to the application API and Django Admin."""

    WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        path = request.path
        should_audit = (
            user is not None
            and user.is_authenticated
            and request.method in self.WRITE_METHODS
            and (path.startswith("/api/v1/") or path.startswith("/admin/"))
            and not path.startswith("/api/v1/auth/")
            and response.status_code < 400
        )
        if should_audit:
            try:
                AuditLog.objects.create(
                    actor=user,
                    action="http.mutation",
                    target_type="http",
                    target_id=path[:100],
                    message=f"{request.method} {path} → {response.status_code}"[:255],
                    ip_address=request.META.get("REMOTE_ADDR") or None,
                    user_agent=request.META.get("HTTP_USER_AGENT", "")[:512],
                )
            except (DatabaseError, ValueError):
                # Logging failures must not turn a successful user action into an error.
                pass
        return response
