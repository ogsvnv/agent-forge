"""JSON authentication and administrator permission decorators."""

from functools import wraps

from django.http import JsonResponse


def api_login_required(view):
    """Return JSON 401 instead of redirecting API clients to an HTML login page."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"detail": "Требуется авторизация."}, status=401)
        return view(request, *args, **kwargs)

    return wrapped


def api_admin_required(view):
    """Restrict an API view to active Django superusers."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"detail": "Требуется авторизация."}, status=401)
        if not request.user.is_superuser:
            return JsonResponse({"detail": "Недостаточно прав."}, status=403)
        return view(request, *args, **kwargs)

    return wrapped
