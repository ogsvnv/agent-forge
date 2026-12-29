"""API for user-authored office chat messages (create, edit, delete)."""

import json
from http import HTTPStatus

from accounts.decorators import api_chat_authorization_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from workflows.models import ChatMessage

MAX_TEXT_LENGTH = 4000


def _parse_payload(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _validate_text(payload: dict) -> tuple[str | None, str | None]:
    """Return (text, error); text is stripped and bounded."""
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return None, "Введите текст сообщения."
    text = text.strip()
    if len(text) > MAX_TEXT_LENGTH:
        return None, f"Сообщение должно быть до {MAX_TEXT_LENGTH} символов."
    return text, None


def _serialize_message(message: ChatMessage) -> dict:
    return {
        "id": str(message.pk),
        "author": message.author.username,
        "text": message.text,
        "is_edited": message.is_edited,
        "created_at": message.created_at.isoformat(),
        "updated_at": message.updated_at.isoformat(),
    }


@api_chat_authorization_required
@require_http_methods(["POST"])
def chat_message_create(request):
    """Create a chat message authored by the current user."""
    payload = _parse_payload(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."}, status=HTTPStatus.BAD_REQUEST
        )
    text, error = _validate_text(payload)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    message = ChatMessage.objects.create(author=request.user, text=text)
    return JsonResponse({"message": _serialize_message(message)}, status=HTTPStatus.CREATED)


@api_chat_authorization_required
@require_http_methods(["PATCH", "DELETE"])
def chat_message_detail(request, message_id):
    """Edit or delete one chat message; only its author may do so."""
    message = get_object_or_404(ChatMessage, pk=message_id)
    if message.author_id != request.user.pk:
        return JsonResponse(
            {"detail": "Можно изменять только собственные сообщения."},
            status=HTTPStatus.FORBIDDEN,
        )
    if request.method == "DELETE":
        message.delete()
        return HttpResponse(status=HTTPStatus.NO_CONTENT)

    payload = _parse_payload(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."}, status=HTTPStatus.BAD_REQUEST
        )
    text, error = _validate_text(payload)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    message.text = text
    message.is_edited = True
    message.save(update_fields=("text", "is_edited", "updated_at"))
    return JsonResponse({"message": _serialize_message(message)})
