from types import SimpleNamespace

from dsh_worker.observability import format_sdk_notification, redact_sensitive_text

EXPECTED_TURN = 2
EXPECTED_REDACTIONS = 4
EXPECTED_WORKER_MESSAGE_LIMIT = 2000


def notification(event_type, data, *, session_id="workflow-step-root"):
    return SimpleNamespace(
        method="session.event",
        payload={
            "sessionId": session_id,
            "event": {"type": event_type, "seq": 17, "data": data},
        },
    )


def test_tool_call_is_summarized_and_sensitive_arguments_are_redacted():
    event = notification(
        "tool/call",
        {
            "callId": "call-1",
            "name": "bash",
            "turn": 2,
            "step": 4,
            "arguments": {
                "command": "git status --short",
                "api_token": "do-not-store-this",
            },
        },
    )
    tool_names = {}

    result = format_sdk_notification(event, tool_names)

    assert result["event_type"] == "dsh.tool_call"
    assert "bash" in result["message"]
    assert "git status --short" in result["message"]
    assert "do-not-store-this" not in result["message"]
    assert "[скрыто]" in result["message"]
    assert result["payload"]["tool_name"] == "bash"
    assert result["payload"]["turn"] == EXPECTED_TURN
    assert tool_names == {"call-1": "bash"}


def test_tool_result_stores_only_outcome_and_output_length():
    event = notification(
        "tool/result",
        {
            "message": {
                "toolCallId": "call-1",
                "content": [{"type": "text", "text": "private file contents"}],
                "isError": False,
            }
        },
    )

    result = format_sdk_notification(event, {"call-1": "read_file"})

    assert result["event_type"] == "dsh.tool_result"
    assert "read_file" in result["message"]
    assert f"{len('private file contents')} символов" in result["message"]
    assert "private file contents" not in result["message"]
    assert result["payload"]["result_length"] == len("private file contents")


def test_assistant_message_redacts_common_tokens():
    event = notification(
        "assistant/message",
        {
            "message": {
                "content": [
                    {"type": "text", "text": "Проверяю репозиторий."},
                    {"type": "text", "text": " Bearer secret-token-value"},
                ]
            }
        },
    )

    result = format_sdk_notification(event)

    assert result["event_type"] == "dsh.assistant"
    assert "Проверяю репозиторий." in result["message"]
    assert "secret-token-value" not in result["message"]
    assert "[скрыто]" in result["message"]


def test_activity_events_are_formatted_and_unrelated_notifications_are_ignored():
    activity = format_sdk_notification(notification("turn/end", {"reason": {"kind": "completed"}}))
    unrelated = format_sdk_notification(
        SimpleNamespace(method="session.status", payload={"status": "idle"})
    )

    assert activity["event_type"] == "dsh.activity"
    assert "completed" in activity["message"]
    assert unrelated is None


def test_short_file_contents_are_not_persisted_in_tool_arguments():
    event = notification(
        "tool/call",
        {
            "callId": "call-write",
            "name": "write_file",
            "arguments": {"path": ".env", "content": "API_TOKEN=short-secret"},
        },
    )

    result = format_sdk_notification(event)

    assert "short-secret" not in result["message"]
    assert "API_TOKEN" not in result["message"]
    assert "содержимое скрыто" in result["message"]


def test_redactor_handles_json_credentials_and_url_userinfo():
    value = (
        '{"api_key":"json-secret","password": "pwd-secret", "authorization":"auth-secret", '
        '"url":"https://user:pass-secret@example.com/repo"}'
    )

    result = redact_sensitive_text(value)

    assert "json-secret" not in result
    assert "pwd-secret" not in result
    assert "auth-secret" not in result
    assert "pass-secret" not in result
    assert result.count("[скрыто]") == EXPECTED_REDACTIONS


def test_nested_file_contents_are_not_persisted_in_tool_arguments():
    event = notification(
        "tool/call",
        {
            "callId": "call-write-nested",
            "name": "write_file",
            "arguments": {
                "path": "settings.json",
                "content": {"secret": "nested-file-content"},
            },
        },
    )

    result = format_sdk_notification(event)

    assert "nested-file-content" not in result["message"]
    assert "содержимое скрыто" in result["message"]


def test_unstructured_arguments_are_not_logged_verbatim():
    event = notification(
        "tool/call",
        {
            "callId": "call-raw",
            "name": "unknown",
            "arguments": "malformed SECRET_TOKEN=must-not-be-stored",
        },
    )

    result = format_sdk_notification(event)

    assert "must-not-be-stored" not in result["message"]
    assert "malformed" not in result["message"]
    assert "аргументы не разобраны" in result["message"]


def test_assistant_message_omits_non_text_reasoning_blocks():
    event = notification(
        "assistant/message",
        {
            "message": {
                "content": [
                    {"type": "text", "text": "Проверка завершена."},
                    {"type": "thinking", "thinking": "private internal reasoning"},
                ]
            }
        },
    )

    result = format_sdk_notification(event)

    assert result["message"] == "Проверка завершена."
    assert "private internal reasoning" not in result["message"]


def test_assistant_message_is_bounded_for_worker_api():
    event = notification(
        "assistant/message",
        {"message": {"content": [{"type": "text", "text": "A" * 4000}]}},
    )

    result = format_sdk_notification(event)

    assert len(result["message"]) <= EXPECTED_WORKER_MESSAGE_LIMIT
    assert result["message"].endswith("… [сообщение сокращено]")
