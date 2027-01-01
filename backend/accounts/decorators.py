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


def api_chat_authorization_required(view):
    """Allow a logged-in session or an agent chat API token (Authorization: Token ...)."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_authenticated:
            return view(request, *args, **kwargs)
        header = request.headers.get("Authorization", "")
        if header.startswith("Token "):
            from agents.models import AgentProfile  # noqa: PLC0415

            token = header.removeprefix("Token ").strip()
            if token:
                profile = (
                    AgentProfile.objects.filter(
                        chat_api_token=token,
                        api_access_enabled=True,
                        user__isnull=False,
                    )
                    .select_related("user")
                    .first()
                )
                if profile is not None and profile.user.is_active:
                    request.user = profile.user
                    return view(request, *args, **kwargs)
        return JsonResponse({"detail": "Требуется авторизация."}, status=401)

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
