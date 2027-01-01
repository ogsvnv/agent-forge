"""JSON authentication and administrator permission decorators."""

from functools import wraps

from django.http import JsonResponse


def _agent_profile_for_token(token):
    from agents.models import AgentProfile  # noqa: PLC0415

    return (
        AgentProfile.objects.filter(
            is_active=True,
            chat_api_token=token,
            api_access_enabled=True,
            user__isnull=False,
            user__is_active=True,
        )
        .select_related("user")
        .first()
    )


def api_login_required(view):
    """Return JSON 401 instead of redirecting API clients to an HTML login page."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"detail": "Требуется авторизация."}, status=401)
        return view(request, *args, **kwargs)

    return wrapped


def api_agent_token_required(view):
    """Require an active employee API token, not a browser session."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Token "):
            return JsonResponse({"detail": "Требуется авторизация."}, status=401)

        token = header.removeprefix("Token ").strip()
        profile = _agent_profile_for_token(token) if token else None
        if profile is None:
            return JsonResponse({"detail": "Требуется авторизация."}, status=401)

        request.user = profile.user
        request.agent_profile = profile
        return view(request, *args, **kwargs)

    return wrapped


def api_chat_authorization_required(view):
    """Allow a logged-in session or an active employee chat API token."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_authenticated:
            return view(request, *args, **kwargs)

        header = request.headers.get("Authorization", "")
        token = header.removeprefix("Token ").strip() if header.startswith("Token ") else ""
        profile = _agent_profile_for_token(token) if token else None
        if profile is not None:
            request.user = profile.user
            request.agent_profile = profile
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
