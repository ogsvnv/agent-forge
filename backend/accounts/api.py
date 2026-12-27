"""Session authentication, user administration, and audit log API."""

import json
from http import HTTPStatus

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import api_admin_required, api_login_required
from accounts.models import AuditLog, BootstrapState

User = get_user_model()


def _read_json(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _user_payload(user):
    return {
        "id": user.pk,
        "username": user.get_username(),
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "is_admin": user.is_superuser,
        "date_joined": user.date_joined.isoformat(),
        "last_login": user.last_login.isoformat() if user.last_login else None,
    }


def _audit(request, *, action, message):
    AuditLog.objects.create(
        actor=request.user,
        action=action,
        target_type="user",
        target_id=str(request.user.pk),
        message=message[:255],
        ip_address=request.META.get("REMOTE_ADDR") or None,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:512],
    )


@ensure_csrf_cookie
@require_GET
def session_status(request):
    """Return the current session and whether the first-admin setup is required."""
    is_authenticated = request.user.is_authenticated
    return JsonResponse(
        {
            "authenticated": is_authenticated,
            "setup_required": not User.objects.exists(),
            "user": _user_payload(request.user) if is_authenticated else None,
        }
    )


@csrf_protect
@require_POST
def initial_admin_setup(request):  # noqa: PLR0911
    """Create and sign in the first and only bootstrap administrator."""
    if User.objects.exists():
        return JsonResponse(
            {"detail": "Первичная настройка уже выполнена."},
            status=HTTPStatus.CONFLICT,
        )

    payload = _read_json(request)
    if payload is None:
        return JsonResponse({"detail": "Некорректный JSON."}, status=HTTPStatus.BAD_REQUEST)

    username = str(payload.get("username", "")).strip()
    email = str(payload.get("email", "")).strip()
    password = payload.get("password", "")
    if not username or not isinstance(password, str) or not password:
        return JsonResponse(
            {"detail": "Укажите логин и пароль."}, status=HTTPStatus.BAD_REQUEST
        )

    candidate = User(username=username, email=email)
    try:
        validate_password(password, user=candidate)
    except ValidationError as error:
        return JsonResponse({"detail": " ".join(error.messages)}, status=HTTPStatus.BAD_REQUEST)

    try:
        with transaction.atomic():
            BootstrapState.objects.select_for_update().get(pk=BootstrapState.INITIAL_ADMIN)
            if User.objects.exists():
                return JsonResponse(
                    {"detail": "Первичная настройка уже выполнена."},
                    status=HTTPStatus.CONFLICT,
                )
            user = User.objects.create_superuser(
                username=username,
                email=email,
                password=password,
            )
    except IntegrityError:
        return JsonResponse(
            {"detail": "Не удалось создать администратора. Проверьте логин."},
            status=HTTPStatus.CONFLICT,
        )

    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    _audit(request, action="auth.bootstrap", message="Создан первый администратор системы.")
    return JsonResponse({"user": _user_payload(user)}, status=HTTPStatus.CREATED)


@csrf_protect
@require_POST
def sign_in(request):
    """Authenticate a user and establish a Django session."""
    if not User.objects.exists():
        return JsonResponse(
            {"detail": "Сначала создайте администратора."}, status=HTTPStatus.CONFLICT
        )

    payload = _read_json(request)
    if payload is None:
        return JsonResponse({"detail": "Некорректный JSON."}, status=HTTPStatus.BAD_REQUEST)

    username = str(payload.get("username", "")).strip()
    password = payload.get("password", "")
    if not username or not isinstance(password, str) or not password:
        return JsonResponse(
            {"detail": "Укажите логин и пароль."}, status=HTTPStatus.BAD_REQUEST
        )

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse(
            {"detail": "Неверный логин или пароль."}, status=HTTPStatus.UNAUTHORIZED
        )

    login(request, user)
    AuditLog.objects.create(
        actor=user,
        action="auth.login",
        target_type="session",
        target_id=str(user.pk),
        message="Успешный вход в систему.",
        ip_address=request.META.get("REMOTE_ADDR") or None,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:512],
    )
    return JsonResponse({"user": _user_payload(user)})


@csrf_protect
@api_login_required
@require_POST
def sign_out(request):
    """Record the actor and terminate the current session."""
    _audit(request, action="auth.logout", message="Выход из системы.")
    logout(request)
    return JsonResponse({"success": True})


@api_admin_required
@require_http_methods(["GET", "POST"])
def user_list_create(request):  # noqa: PLR0911
    """List accounts or create a regular account (admin promotion is explicit)."""
    if request.method == "GET":
        users = User.objects.order_by("-is_superuser", "username")
        return JsonResponse({"users": [_user_payload(user) for user in users]})

    payload = _read_json(request)
    if payload is None:
        return JsonResponse({"detail": "Некорректный JSON."}, status=HTTPStatus.BAD_REQUEST)

    username = str(payload.get("username", "")).strip()
    email = str(payload.get("email", "")).strip()
    password = payload.get("password", "")
    is_admin = payload.get("is_admin", False)
    if not username or not isinstance(password, str) or not password:
        return JsonResponse(
            {"detail": "Укажите логин и пароль."}, status=HTTPStatus.BAD_REQUEST
        )
    if not isinstance(is_admin, bool):
        return JsonResponse(
            {"detail": "Поле is_admin должно быть логическим."},
            status=HTTPStatus.BAD_REQUEST,
        )

    candidate = User(username=username, email=email)
    try:
        validate_password(password, user=candidate)
    except ValidationError as error:
        return JsonResponse({"detail": " ".join(error.messages)}, status=HTTPStatus.BAD_REQUEST)

    try:
        user = User.objects.create_user(username=username, email=email, password=password)
    except IntegrityError:
        return JsonResponse(
            {"detail": "Пользователь с таким логином уже существует."},
            status=HTTPStatus.CONFLICT,
        )

    if is_admin:
        user.is_staff = True
        user.is_superuser = True
        user.save(update_fields=("is_staff", "is_superuser"))

    return JsonResponse({"user": _user_payload(user)}, status=HTTPStatus.CREATED)


@api_admin_required
@require_http_methods(["PATCH"])
def user_detail(request, user_id):  # noqa: PLR0911, PLR0912
    """Update profile fields, activation or administrator privileges."""
    payload = _read_json(request)
    if payload is None:
        return JsonResponse({"detail": "Некорректный JSON."}, status=HTTPStatus.BAD_REQUEST)

    allowed_fields = {"email", "first_name", "last_name", "is_active", "is_admin"}
    if not payload or set(payload) - allowed_fields:
        return JsonResponse(
            {"detail": "Переданы пустые или неподдерживаемые поля."},
            status=HTTPStatus.BAD_REQUEST,
        )

    with transaction.atomic():
        try:
            user = User.objects.select_for_update().get(pk=user_id)
        except User.DoesNotExist:
            return JsonResponse({"detail": "Пользователь не найден."}, status=HTTPStatus.NOT_FOUND)

        if "is_active" in payload:
            if not isinstance(payload["is_active"], bool):
                return JsonResponse(
                    {"detail": "Поле is_active должно быть логическим."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            if user.pk == request.user.pk and not payload["is_active"]:
                return JsonResponse(
                    {"detail": "Нельзя заблокировать собственную учётную запись."},
                    status=HTTPStatus.BAD_REQUEST,
                )

        if "is_admin" in payload and not isinstance(payload["is_admin"], bool):
            return JsonResponse(
                {"detail": "Поле is_admin должно быть логическим."},
                status=HTTPStatus.BAD_REQUEST,
            )

        will_be_admin = payload.get("is_admin", user.is_superuser)
        will_be_active = payload.get("is_active", user.is_active)
        if user.is_superuser and user.is_active and not (will_be_admin and will_be_active):
            active_admins = User.objects.filter(is_superuser=True, is_active=True).count()
            if active_admins <= 1:
                return JsonResponse(
                    {"detail": "В системе должен оставаться хотя бы один активный администратор."},
                    status=HTTPStatus.BAD_REQUEST,
                )

        for field in ("email", "first_name", "last_name"):
            if field in payload:
                value = payload[field]
                if not isinstance(value, str):
                    return JsonResponse(
                        {"detail": f"Поле {field} должно быть строкой."},
                        status=HTTPStatus.BAD_REQUEST,
                    )
                setattr(user, field, value.strip())

        if "is_active" in payload:
            user.is_active = will_be_active
        if "is_admin" in payload:
            user.is_superuser = will_be_admin
            user.is_staff = will_be_admin
        user.save()

    return JsonResponse({"user": _user_payload(user)})


@api_admin_required
@require_GET
def audit_log_list(request):
    """Return the newest audit records, capped to prevent unbounded responses."""
    try:
        limit = int(request.GET.get("limit", "100"))
    except ValueError:
        limit = 100
    limit = min(max(limit, 1), 200)

    entries = AuditLog.objects.select_related("actor").all()[:limit]
    return JsonResponse(
        {
            "entries": [
                {
                    "id": entry.pk,
                    "actor": entry.actor.get_username() if entry.actor else "Система",
                    "action": entry.action,
                    "target_type": entry.target_type,
                    "target_id": entry.target_id,
                    "message": entry.message,
                    "ip_address": entry.ip_address,
                    "created_at": entry.created_at.isoformat(),
                }
                for entry in entries
            ]
        }
    )
