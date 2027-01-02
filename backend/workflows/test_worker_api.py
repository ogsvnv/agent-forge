"""Tests for the authenticated DSH Worker JSON API."""

import json
import uuid
from datetime import timedelta
from http import HTTPStatus

from agents.models import AgentProfile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from workflows.models import (
    DshPromptLog,
    WorkflowEvent,
    WorkflowRun,
    WorkflowStep,
    WorkflowTask,
)


@override_settings(DSH_WORKER_API_TOKEN="test-worker-token")
class DshWorkerApiTests(TestCase):
    def setUp(self):
        agent = AgentProfile.objects.get(slug="developer")
        self.run = WorkflowRun.objects.create(title="Worker API")
        self.step = WorkflowStep.objects.create(
            run=self.run,
            agent=agent,
            key="implementation",
            title="Implement feature",
        )
        self.worker_id = "dsh-worker-test:123:task-1"
        self.event_url = reverse("dsh-worker-event", args=(self.step.pk,))
        self.heartbeat_url = reverse("dsh-worker-heartbeat", args=(self.step.pk,))
        self.prompt_url = reverse("dsh-worker-prompt", args=(self.step.pk,))

    def post(self, url, payload, token="test-worker-token"):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            **headers,
        )

    def test_worker_api_rejects_missing_or_invalid_token(self):
        payload = {
            "schema_version": "1.0",
            "worker_id": self.worker_id,
            "event_type": "dsh.started",
            "event_id": "event-1",
            "payload": {},
        }
        self.assertEqual(
            self.post(self.event_url, payload, token="").status_code,
            HTTPStatus.UNAUTHORIZED,
        )
        self.assertEqual(
            self.post(self.event_url, payload, token="wrong").status_code,
            HTTPStatus.UNAUTHORIZED,
        )

    @override_settings(DSH_WORKER_API_TOKEN="")
    def test_worker_api_fails_closed_when_token_is_not_configured(self):
        response = self.post(
            self.event_url,
            {"schema_version": "1.0", "worker_id": self.worker_id},
        )
        self.assertEqual(response.status_code, HTTPStatus.SERVICE_UNAVAILABLE)

    def test_start_event_claims_step_and_returns_json_status(self):
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "message": "DSH начал работу.",
                "event_id": "event-started-1",
                "payload": {"session_id": "session-1"},
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["schema_version"], "1.0")
        self.assertEqual(response.json()["step_status"], WorkflowStep.Status.RUNNING)
        self.step.refresh_from_db()
        self.assertEqual(self.step.worker_id, self.worker_id)
        self.assertIsNotNone(self.step.heartbeat_at)
        self.assertEqual(self.step.dsh_session_id, "session-1")

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_worker_api_is_exempt_from_https_redirect(self):
        # The dsh-worker talks to the backend over plain HTTP on loopback;
        # the internal API must answer directly instead of 301-redirecting
        # to HTTPS (which urllib cannot follow for POSTs).
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-https-exempt",
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["step_status"], WorkflowStep.Status.RUNNING)

    def test_heartbeat_updates_only_for_current_worker(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-heartbeat",
            },
        )
        old_timestamp = timezone.now() - timedelta(minutes=2)
        WorkflowStep.objects.filter(pk=self.step.pk).update(heartbeat_at=old_timestamp)

        response = self.post(
            self.heartbeat_url,
            {"schema_version": "1.0", "worker_id": self.worker_id},
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.step.refresh_from_db()
        self.assertGreater(self.step.heartbeat_at, old_timestamp)

        stale = self.post(
            self.heartbeat_url,
            {"schema_version": "1.0", "worker_id": "another-worker"},
        )
        self.assertEqual(stale.status_code, HTTPStatus.CONFLICT)

    def test_non_start_event_requires_current_worker_ownership(self):
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.progress",
                "event_id": "event-progress-without-start",
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(WorkflowEvent.objects.count(), 0)

    def test_worker_api_accepts_sdk_tool_events_without_changing_step_status(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-sdk-trace",
            },
        )

        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.tool_call",
                "message": 'Инструмент: bash({"command":"git status"})',
                "event_id": "event-sdk-tool-call",
                "payload": {"tool_name": "bash", "arguments": '{"command":"git status"}'},
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.step.refresh_from_db()
        event = WorkflowEvent.objects.get(external_id="event-sdk-tool-call")
        self.assertEqual(event.source, WorkflowEvent.Source.DSH)
        self.assertEqual(event.event_type, "dsh.tool_call")
        self.assertEqual(self.step.status, WorkflowStep.Status.RUNNING)
        self.assertEqual(self.step.last_message, event.message)

    def test_duplicate_events_are_idempotent(self):
        payload = {
            "schema_version": "1.0",
            "worker_id": self.worker_id,
            "event_type": "dsh.started",
            "event_id": "event-idempotent",
        }
        first = self.post(self.event_url, payload)
        second = self.post(self.event_url, payload)
        self.assertEqual(first.status_code, HTTPStatus.OK)
        self.assertEqual(second.status_code, HTTPStatus.OK)
        self.assertEqual(WorkflowEvent.objects.count(), 1)

    def test_completion_persists_result_and_releases_worker_ownership(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-completion",
            },
        )
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.completed",
                "message": "Готово.",
                "event_id": "event-completed",
                "payload": {"result": "Результат задачи."},
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.step.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)
        self.assertEqual(self.step.result, "Результат задачи.")
        self.assertEqual(self.step.worker_id, "")

        late_event = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.progress",
                "event_id": "event-late",
            },
        )
        self.assertEqual(late_event.status_code, HTTPStatus.CONFLICT)

    def test_duplicate_completion_is_idempotent_after_lease_is_released(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-duplicate-complete",
            },
        )
        payload = {
            "schema_version": "1.0",
            "worker_id": self.worker_id,
            "event_type": "dsh.completed",
            "event_id": "event-completion-retry",
            "payload": {"result": "completed"},
        }
        first = self.post(self.event_url, payload)
        second = self.post(self.event_url, payload)

        self.assertEqual(first.status_code, HTTPStatus.OK)
        self.assertEqual(second.status_code, HTTPStatus.OK)
        self.assertEqual(first.json()["event_id"], second.json()["event_id"])
        self.assertEqual(WorkflowEvent.objects.count(), 2)

    def test_new_worker_claims_step_and_fences_previous_worker(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-lease-owner",
            },
        )
        replacement = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": "replacement-worker",
                "event_type": "dsh.started",
                "event_id": "event-started-replacement",
            },
        )
        stale_event = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.progress",
                "event_id": "event-old-worker-progress",
            },
        )

        self.assertEqual(replacement.status_code, HTTPStatus.OK)
        self.assertEqual(stale_event.status_code, HTTPStatus.CONFLICT)
        self.step.refresh_from_db()
        self.assertEqual(self.step.worker_id, "replacement-worker")

    def test_invalid_json_contract_is_rejected(self):
        invalid_version = self.post(
            self.event_url,
            {
                "schema_version": "2.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-version",
            },
        )
        invalid_event = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": ["not", "a", "string"],
                "event_id": "event-invalid-type",
            },
        )
        self.assertEqual(invalid_version.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(invalid_event.status_code, HTTPStatus.BAD_REQUEST)

    def test_cleanup_candidates_include_only_expired_terminal_steps(self):
        old = timezone.now() - timedelta(days=8)
        recent = timezone.now() - timedelta(days=2)
        succeeded = WorkflowStep.objects.create(
            run=self.run,
            agent=self.step.agent,
            key="old-success",
            title="Old successful step",
            status=WorkflowStep.Status.SUCCEEDED,
            finished_at=old,
        )
        cancelled = WorkflowStep.objects.create(
            run=WorkflowRun.objects.create(title="Cancelled run"),
            agent=self.step.agent,
            key="old-cancelled",
            title="Old cancelled step",
            status=WorkflowStep.Status.CANCELLED,
            finished_at=timezone.now() - timedelta(days=2),
        )
        WorkflowStep.objects.filter(pk=self.step.pk).update(
            status=WorkflowStep.Status.FAILED,
            finished_at=recent,
        )
        response = self.post(
            reverse("dsh-worker-cleanup-candidates"),
            {"schema_version": "1.0"},
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(
            set(response.json()["step_ids"]),
            {str(succeeded.pk), str(cancelled.pk)},
        )

    def test_cleanup_candidates_require_worker_authentication(self):
        response = self.post(
            reverse("dsh-worker-cleanup-candidates"),
            {"schema_version": "1.0"},
            token="wrong",
        )
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_cleanup_complete_marks_only_terminal_steps(self):
        old = timezone.now() - timedelta(days=8)
        succeeded = WorkflowStep.objects.create(
            run=self.run,
            agent=self.step.agent,
            key="cleanup-ack-success",
            title="Cleanup acknowledgement",
            status=WorkflowStep.Status.SUCCEEDED,
            finished_at=old,
        )
        recent_failed = WorkflowStep.objects.create(
            run=WorkflowRun.objects.create(title="Recent failed run"),
            agent=self.step.agent,
            key="cleanup-ack-recent-failure",
            title="Recent failure",
            status=WorkflowStep.Status.FAILED,
            finished_at=timezone.now() - timedelta(days=2),
        )

        response = self.post(
            reverse("dsh-worker-cleanup-complete"),
            {
                "schema_version": "1.0",
                "step_ids": [
                    str(succeeded.pk),
                    str(recent_failed.pk),
                    str(self.step.pk),
                ],
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["updated"], 1)
        succeeded.refresh_from_db()
        self.step.refresh_from_db()
        self.assertIsNotNone(succeeded.workspace_cleaned_at)
        recent_failed.refresh_from_db()
        self.assertIsNone(recent_failed.workspace_cleaned_at)
        self.assertIsNone(self.step.workspace_cleaned_at)

        candidates = self.post(
            reverse("dsh-worker-cleanup-candidates"),
            {"schema_version": "1.0"},
        )
        self.assertNotIn(str(succeeded.pk), candidates.json()["step_ids"])

    def test_cleanup_complete_requires_worker_authentication(self):
        response = self.post(
            reverse("dsh-worker-cleanup-complete"),
            {"schema_version": "1.0", "step_ids": [str(self.step.pk)]},
            token="wrong",
        )
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_prompt_is_saved_exactly_and_duplicate_requests_are_idempotent(self):
        started = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-prompt",
                "payload": {"session_id": "session-prompt"},
            },
        )
        self.assertEqual(started.status_code, HTTPStatus.OK)
        payload = {
            "schema_version": "1.0",
            "worker_id": self.worker_id,
            "session_id": "session-prompt",
            "attempt_id": "attempt-prompt-1",
            "prompt_type": "task",
            "prompt": "Проверь проект.\nСохрани точные пробелы и переносы строк.",
        }

        first = self.post(self.prompt_url, payload)
        second = self.post(self.prompt_url, payload)

        self.assertEqual(first.status_code, HTTPStatus.OK)
        self.assertTrue(first.json()["created"])
        self.assertEqual(second.status_code, HTTPStatus.OK)
        self.assertFalse(second.json()["created"])
        self.assertEqual(first.json()["prompt_id"], second.json()["prompt_id"])
        self.assertEqual(DshPromptLog.objects.count(), 1)
        prompt_log = DshPromptLog.objects.get()
        self.assertEqual(prompt_log.step, self.step)
        self.assertEqual(prompt_log.prompt, payload["prompt"])
        self.assertEqual(prompt_log.prompt_type, DshPromptLog.PromptType.TASK)
        self.assertEqual(prompt_log.session_id, "session-prompt")
        self.assertEqual(prompt_log.attempt_id, "attempt-prompt-1")

    def test_prompt_log_rejects_stale_worker_and_wrong_session(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-prompt-owner",
                "payload": {"session_id": "session-prompt-owner"},
            },
        )
        payload = {
            "schema_version": "1.0",
            "worker_id": "stale-worker",
            "session_id": "session-prompt-owner",
            "attempt_id": "attempt-prompt-stale",
            "prompt_type": "task",
            "prompt": "Не должен сохраниться.",
        }
        stale = self.post(self.prompt_url, payload)
        wrong_session = self.post(
            self.prompt_url,
            {**payload, "worker_id": self.worker_id, "session_id": "wrong-session"},
        )

        self.assertEqual(stale.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(wrong_session.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(DshPromptLog.objects.count(), 0)

    def test_prompt_log_validates_payload_and_worker_authentication(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "event-started-prompt-validation",
                "payload": {"session_id": "session-validation"},
            },
        )
        payload = {
            "schema_version": "1.0",
            "worker_id": self.worker_id,
            "session_id": "session-validation",
            "attempt_id": "attempt-invalid",
            "prompt_type": "unknown",
            "prompt": "Implement the task.",
        }
        invalid = self.post(self.prompt_url, payload)
        unauthorized = self.post(
            self.prompt_url,
            {**payload, "prompt_type": "task"},
            token="wrong",
        )

        self.assertEqual(invalid.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(unauthorized.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertEqual(DshPromptLog.objects.count(), 0)


@override_settings(DSH_WORKER_API_TOKEN="test-worker-token")
class DshWorkerTaskApiTests(TestCase):
    """Verify the task-scoped DSH Worker JSON API mirrors the step API."""

    def setUp(self):
        self.agent = AgentProfile.objects.get(slug="developer")
        self.run = WorkflowRun.objects.create(title="Worker task API")
        self.task = WorkflowTask.objects.create(
            run=self.run,
            agent=self.agent,
            title="Implement feature",
            description="Do the thing.",
        )
        self.worker_id = "dsh-worker-test:123:task-1"
        self.event_url = reverse("dsh-worker-task-event", args=(self.task.pk,))
        self.heartbeat_url = reverse("dsh-worker-task-heartbeat", args=(self.task.pk,))

    def post(self, url, payload, token="test-worker-token"):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        return self.client.post(
            url,
            data=json.dumps(payload),
            content_type="application/json",
            **headers,
        )

    def test_start_event_claims_task_and_returns_json_status(self):
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "message": "DSH начал работу.",
                "event_id": "task-event-started-1",
                "payload": {"session_id": "task-session-1"},
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["task_status"], WorkflowTask.Status.RUNNING)
        self.task.refresh_from_db()
        self.assertEqual(self.task.worker_id, self.worker_id)
        self.assertIsNotNone(self.task.heartbeat_at)
        self.assertEqual(self.task.dsh_session_id, "task-session-1")
        self.assertTrue(WorkflowEvent.objects.filter(task=self.task).exists())

    def test_heartbeat_updates_only_for_current_worker(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "task-event-started-heartbeat",
            },
        )
        old_timestamp = timezone.now() - timedelta(minutes=2)
        WorkflowTask.objects.filter(pk=self.task.pk).update(heartbeat_at=old_timestamp)

        response = self.post(
            self.heartbeat_url,
            {"schema_version": "1.0", "worker_id": self.worker_id},
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.task.refresh_from_db()
        self.assertGreater(self.task.heartbeat_at, old_timestamp)

        stale = self.post(
            self.heartbeat_url,
            {"schema_version": "1.0", "worker_id": "another-worker"},
        )
        self.assertEqual(stale.status_code, HTTPStatus.CONFLICT)

    def test_completion_persists_result_and_releases_worker_ownership(self):
        self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "task-event-started-complete",
            },
        )
        response = self.post(
            self.event_url,
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.completed",
                "message": "Готово.",
                "event_id": "task-event-completed",
                "payload": {"result": "Final result text."},
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["task_status"], WorkflowTask.Status.SUCCEEDED)
        self.task.refresh_from_db()
        self.assertEqual(self.task.result, "Final result text.")
        self.assertEqual(self.task.worker_id, "")
        self.assertIsNotNone(self.task.finished_at)

    def test_unknown_task_returns_404(self):
        response = self.post(
            reverse("dsh-worker-task-event", args=(uuid.uuid4(),)),
            {
                "schema_version": "1.0",
                "worker_id": self.worker_id,
                "event_type": "dsh.started",
                "event_id": "task-event-unknown",
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_cleanup_candidates_include_expired_terminal_tasks(self):
        old = timezone.now() - timedelta(days=30)
        WorkflowTask.objects.filter(pk=self.task.pk).update(
            status=WorkflowTask.Status.SUCCEEDED,
            finished_at=old,
        )
        response = self.post(
            reverse("dsh-worker-cleanup-candidates"),
            {"schema_version": "1.0"},
        )
        self.assertIn(str(self.task.pk), response.json()["task_ids"])

    def test_cleanup_complete_marks_terminal_tasks(self):
        old = timezone.now() - timedelta(days=30)
        WorkflowTask.objects.filter(pk=self.task.pk).update(
            status=WorkflowTask.Status.SUCCEEDED,
            finished_at=old,
        )
        response = self.post(
            reverse("dsh-worker-cleanup-complete"),
            {"schema_version": "1.0", "task_ids": [str(self.task.pk)]},
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["updated_tasks"], 1)
        self.task.refresh_from_db()
        self.assertIsNotNone(self.task.workspace_cleaned_at)
