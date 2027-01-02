"""Sanitize and summarize the activity notifications emitted by the DSH SDK."""

import json
import re
from typing import Any

SENSITIVE_FIELD = re.compile(
    r"(?:token|secret|password|authorization|cookie|access[_-]?key|api[_-]?key|private[_-]?key|credential)",
    re.IGNORECASE,
)
SECRET_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*", re.IGNORECASE),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,})\b"),
    re.compile(r"\b(?:sk-|rk-)[A-Za-z0-9_-]{16,}\b"),
    re.compile(
        r"""\b([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|AUTHORIZATION|COOKIE|ACCESS[_-]?KEY|API[_-]?KEY|PRIVATE[_-]?KEY|CREDENTIAL)[A-Z0-9_]*"""
        r"""["']?\s*[:=]\s*["']?)([^"'\s,;}]+)""",
        re.IGNORECASE,
    ),
    re.compile(r"""\b(https?://)[^/@\s:]+:[^/@\s]+@""", re.IGNORECASE),
)
CONTENT_FIELDS = {
    "content",
    "contents",
    "text",
    "body",
    "patch",
    "diff",
    "code",
    "prompt",
}
MAX_ARGUMENTS_LENGTH = 900
MAX_ARGUMENT_VALUE_LENGTH = 400
MAX_ASSISTANT_MESSAGE_LENGTH = 1900


def redact_sensitive_text(value: str) -> str:
    """Remove common credential formats from text before it enters logs."""
    redacted = value
    for pattern in SECRET_PATTERNS:
        replacement = r"\1[скрыто]" if pattern.groups else "[скрыто]"
        if pattern.groups:
            redacted = pattern.sub(replacement, redacted)
        else:
            redacted = pattern.sub("[скрыто]", redacted)
    return redacted


def _sanitize_value(value: Any, key: str = "") -> Any:  # noqa: PLR0911
    if key and SENSITIVE_FIELD.search(key):
        return "[скрыто]"
    if key.lower() in CONTENT_FIELDS and value:
        size = len(value) if isinstance(value, (str, list, dict)) else 0
        suffix = f": {size} элементов" if not isinstance(value, str) and size else ""
        suffix = f": {size} символов" if isinstance(value, str) else suffix
        return f"[содержимое скрыто{suffix}]"
    if isinstance(value, dict):
        return {
            str(item_key): _sanitize_value(item, str(item_key)) for item_key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str):
        return redact_sensitive_text(value[:MAX_ARGUMENT_VALUE_LENGTH])
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:MAX_ARGUMENT_VALUE_LENGTH]


def _format_arguments(arguments: Any) -> str:
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return f"[аргументы не разобраны: {len(arguments)} символов]"
    safe_arguments = _sanitize_value(arguments)
    formatted = json.dumps(safe_arguments, ensure_ascii=False, separators=(",", ":"))
    if len(formatted) > MAX_ARGUMENTS_LENGTH:
        return formatted[:MAX_ARGUMENTS_LENGTH] + "…"
    return formatted


def _tool_result_length(message: dict[str, Any]) -> int:
    content = message.get("content")
    if not isinstance(content, list):
        return 0
    return sum(
        len(block.get("text", ""))
        for block in content
        if isinstance(block, dict) and isinstance(block.get("text"), str)
    )


def format_sdk_notification(  # noqa: PLR0911, PLR0912, PLR0915
    notification: Any,
    tool_names: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Convert one SDK notification into a concise, safe timeline event."""
    if getattr(notification, "method", None) != "session.event":
        return None

    envelope = getattr(notification, "payload", None)
    if not isinstance(envelope, dict):
        return None
    event = envelope.get("event")
    if not isinstance(event, dict):
        return None

    event_type = event.get("type")
    data = event.get("data")
    if not isinstance(event_type, str) or not isinstance(data, dict):
        return None

    session_id = envelope.get("sessionId")
    session_hint = session_id[-8:] if isinstance(session_id, str) else ""
    context: dict[str, Any] = {}
    if session_hint:
        context["sdk_session"] = session_hint
    for field in ("turn", "step"):
        value = data.get(field)
        if isinstance(value, int) and not isinstance(value, bool):
            context[field] = value

    if event_type == "tool/call":
        name = data.get("name")
        name = name if isinstance(name, str) and name else "unknown"
        call_id = data.get("callId")
        if isinstance(call_id, str) and tool_names is not None:
            tool_names[call_id] = name
        arguments = _format_arguments(data.get("arguments", ""))
        message = f"Инструмент: {name}"
        if arguments:
            message += f"({arguments})"
        context.update({"tool_name": name, "arguments": arguments})
        return {"event_type": "dsh.tool_call", "message": message[:2000], "payload": context}

    if event_type == "tool/result":
        tool_message = data.get("message")
        if not isinstance(tool_message, dict):
            tool_message = {}
        call_id = tool_message.get("toolCallId") or data.get("callId")
        name = (
            tool_names.get(call_id, "инструмент")
            if tool_names and isinstance(call_id, str)
            else "инструмент"
        )
        output_length = _tool_result_length(tool_message)
        is_error = bool(tool_message.get("isError"))
        outcome = "ошибка" if is_error else "завершён"
        message = f"Инструмент {name}: {outcome}; вывод — {output_length} символов."
        context.update({"tool_name": name, "is_error": is_error, "result_length": output_length})
        return {"event_type": "dsh.tool_result", "message": message, "payload": context}

    if event_type == "assistant/message":
        assistant_message = data.get("message")
        content = assistant_message.get("content") if isinstance(assistant_message, dict) else None
        if not isinstance(content, list):
            return None
        text_parts = [
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
            and block["text"].strip()
        ]
        assistant_text = redact_sensitive_text("\n".join(text_parts)).strip()
        if not assistant_text:
            return None
        if len(assistant_text) > MAX_ASSISTANT_MESSAGE_LENGTH:
            assistant_text = (
                assistant_text[:MAX_ASSISTANT_MESSAGE_LENGTH] + "… [сообщение сокращено]"
            )
        return {
            "event_type": "dsh.assistant",
            "message": assistant_text,
            "payload": context,
        }

    activity_messages = {
        "turn/start": "Начат ход модели.",
        "step/start": "Начат шаг модели.",
        "step/end": "Шаг модели завершён.",
    }
    if event_type in activity_messages:
        message = activity_messages[event_type]
    elif event_type == "turn/end":
        reason = data.get("reason")
        kind = reason.get("kind") if isinstance(reason, dict) else None
        message = (
            f"Ход модели завершён ({kind})." if isinstance(kind, str) else "Ход модели завершён."
        )
    elif event_type == "subagent.started":
        child_id = data.get("childSessionId")
        suffix = child_id[-8:] if isinstance(child_id, str) else "unknown"
        message = f"Запущен подагент {suffix}."
        context["child_session"] = suffix
    elif event_type == "subagent.completed":
        child_id = data.get("childSessionId")
        suffix = child_id[-8:] if isinstance(child_id, str) else "unknown"
        message = f"Подагент {suffix} завершил работу."
        context["child_session"] = suffix
    else:
        return None

    return {"event_type": "dsh.activity", "message": message, "payload": context}
