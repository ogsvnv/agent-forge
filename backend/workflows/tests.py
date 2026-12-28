"""Tests for workflow persistence and live office projections."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentProfile
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from projects.models import Project, ProjectStage

from workflows.client import enqueue_dsh_execution
from workflows.events import record_workflow_event
from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep
from workflows.orchestration import (
    dispatch_ready_project_steps,
    normalize_github_repository_url,
)
from workflows.pipeline import PROJECT_PIPELINE
from workflows.signals import on_task_postrun, on_task_prerun


class OfficeApiTests(TestCase):
    """Verify that the office is built from persisted employee records."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="office-admin", email="office@example.com", password="test-pass-123"
        )
        self.client.force_login(user)

    def test_office_returns_seeded_employee_profiles_as_idle(self):
        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(payload["counts"]["total"], 6)
        self.assertEqual(payload["counts"]["working"], 0)
        self.assertEqual(payload["counts"]["review"], 0)
        self.assertEqual(
            {agent["id"] for agent in payload["agents"]},
            {"project-manager", "architect", "developer", "reviewer", "tester", "release"},
        )
        self.assertEqual(payload["events"], [])

    def test_office_reflects_active_workflow_step(self):
        agent = AgentProfile.objects.get(slug="developer")
        run = WorkflowRun.objects.create(title="Подключить live office")
        step = WorkflowStep.objects.create(
            run=run,
            agent=agent,
            key="implement",
            title="Подключить API офиса",
        )

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.started",
            message="DSH приступил к реализации.",
            external_id="evt-start-1",
        )

        payload = self.client.get(reverse("office-summary")).json()
        developer = next(item for item in payload["agents"] if item["id"] == "developer")
        self.assertEqual(developer["state"], "working")
        self.assertEqual(developer["status"], "В работе")
        self.assertEqual(developer["task"], "DSH приступил к реализации.")
        self.assertEqual(payload["counts"]["working"], 1)

    def test_office_chat_returns_event_author_message_and_workflow_context(self):
        agent = AgentProfile.objects.get(slug="architect")
        run = WorkflowRun.objects.create(title="Подготовить архитектуру Agent Forge")
        step = WorkflowStep.objects.create(
            run=run,
            agent=agent,
            key="design",
            title="Изучить структуру репозитория",
        )
        event = record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.message",
            message="Изучил структуру репозитория и подготовил выводы.",
            external_id="chat-message-1",
        )

        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        message = response.json()["events"][0]
        self.assertEqual(message["id"], str(event.pk))
        self.assertEqual(message["agent"], "Architect")
        self.assertEqual(message["role"], agent.role)
        self.assertEqual(
            message["message"],
            "Изучил структуру репозитория и подготовил выводы.",
        )
        self.assertEqual(message["run_title"], run.title)
        self.assertEqual(message["step_title"], step.title)
        self.assertEqual(message["event_type"], "dsh.message")
        self.assertEqual(message["source"], WorkflowEvent.Source.DSH)
        self.assertEqual(message["source_label"], "DSH")


class OfficeApiAuthenticationTests(TestCase):
    """Ensure the live office snapshot is private."""

    def test_office_requires_login(self):
        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)


class WorkflowEventTests(TestCase):
    """Verify event idempotency and state transitions."""

    def setUp(self):
        self.agent = AgentProfile.objects.get(slug="architect")
        self.run = WorkflowRun.objects.create(title="Тест workflow")
        self.step = WorkflowStep.objects.create(
            run=self.run,
            agent=self.agent,
            key="design",
            title="Спроектировать решение",
        )

    def test_dsh_event_is_persisted_and_moves_step_to_review(self):
        event = record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="review.started",
            message="Результат передан на ревью.",
            payload={"session_id": "session-123"},
            external_id="dsh-event-1",
        )

        self.step.refresh_from_db()
        self.run.refresh_from_db()
        self.assertEqual(event.source, WorkflowEvent.Source.DSH)
        self.assertEqual(self.step.status, WorkflowStep.Status.REVIEW)
        self.assertEqual(self.run.status, WorkflowRun.Status.WAITING)
        self.assertEqual(self.step.last_message, "Результат передан на ревью.")
        self.assertEqual(self.step.dsh_session_id, "session-123")

    def test_duplicate_external_event_does_not_create_duplicate(self):
        kwargs = {
            "step_id": self.step.pk,
            "source": WorkflowEvent.Source.DSH,
            "event_type": "dsh.progress",
            "message": "Выполняется.",
            "external_id": "same-event-id",
        }
        first = record_workflow_event(**kwargs)
        second = record_workflow_event(**kwargs)

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(WorkflowEvent.objects.count(), 1)

    def test_successful_celery_step_updates_run_and_finishes_step(self):
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.CELERY,
            event_type="task.started",
            payload={"task_id": "task-1"},
            external_id="task-1:started",
        )
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.CELERY,
            event_type="task.succeeded",
            payload={"task_id": "task-1"},
            external_id="task-1:succeeded",
        )

        self.step.refresh_from_db()
        self.run.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)
        self.assertEqual(self.step.celery_task_id, "task-1")
        self.assertIsNotNone(self.step.started_at)
        self.assertIsNotNone(self.step.finished_at)
        self.assertEqual(self.run.status, WorkflowRun.Status.SUCCEEDED)

    def test_celery_lifecycle_signals_are_scoped_to_workflow_tasks(self):
        sender = type("TrackedTask", (), {"name": "workflow.execute"})()
        signal_kwargs = {"kwargs": {"workflow_step_id": str(self.step.pk)}}

        on_task_prerun(sender, "celery-task-1", **signal_kwargs)
        on_task_postrun(sender, "celery-task-1", state="SUCCESS", **signal_kwargs)

        self.step.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)
        self.assertEqual(self.step.celery_task_id, "celery-task-1")
        self.assertEqual(self.step.events.count(), 2)

    def test_terminal_step_does_not_return_to_running(self):
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
        )
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.progress",
            message="Late progress event.",
        )

        self.step.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)


class WorkflowStepConstraintTests(TestCase):
    """Ensure one employee cannot occupy two active steps at once."""

    def test_agent_cannot_have_two_active_steps(self):
        agent = AgentProfile.objects.get(slug="reviewer")
        first_run = WorkflowRun.objects.create(title="Первый запуск")
        second_run = WorkflowRun.objects.create(title="Второй запуск")
        WorkflowStep.objects.create(
            run=first_run,
            agent=agent,
            key="review",
            title="Проверить изменения",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkflowStep.objects.create(
                run=second_run,
                agent=agent,
                key="review",
                title="Второе ревью",
            )


class ProjectWorkflowOrchestrationTests(TestCase):
    """Verify project workflow dispatch, handoff context, and quality gates."""

    def setUp(self):
        self.project = Project.objects.create(
            name="Agent Forge automation",
            description="Build an AI development company.",
            repository_url="https://github.com/ogsvnv/agent-forge",
            default_branch="main",
        )
        self.run = self.project.workflow_run

    @staticmethod
    def _enqueue(**kwargs):
        return kwargs["task_id"]

    def _dispatch_one(self):
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            return dispatch_ready_project_steps()

    def _complete(self, step, result):
        return record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message=result[:500],
            payload={
                "result": result,
                "branch": f"agent-forge/workflow-{step.pk}",
                "commit_sha": f"commit-{step.key}",
            },
            external_id=f"pipeline:{step.pk}:completed",
        )

    def test_first_project_step_is_assigned_to_project_manager(self):
        self.assertEqual(self._dispatch_one(), 1)

        step = self.run.steps.get()
        self.assertEqual(step.key, "intake")
        self.assertEqual(step.agent.slug, "project-manager")
        self.assertEqual(step.base_branch, "main")
        self.assertIn("Build an AI development company.", step.prompt)
        self.assertEqual(step.celery_task_id, f"workflow-step-{step.pk}")
        self.assertTrue(
            WorkflowEvent.objects.filter(
                step=step,
                source=WorkflowEvent.Source.SYSTEM,
                event_type="step.assigned",
            ).exists()
        )

    def test_architect_receives_project_manager_result_and_branch(self):
        self._dispatch_one()
        intake = self.run.steps.get(key="intake")
        self._complete(intake, "Цель и критерии приёмки проекта.")

        self.assertEqual(self._dispatch_one(), 1)
        architect = self.run.steps.get(key="architecture")
        self.assertEqual(architect.agent.slug, "architect")
        self.assertEqual(architect.base_branch, f"agent-forge/workflow-{intake.pk}")
        self.assertIn("Цель и критерии приёмки проекта.", architect.prompt)

    def test_pipeline_dispatches_all_employees_and_completes_project(self):
        results = {
            "intake": "Требования и критерии приёмки подготовлены.",
            "architecture": "Архитектура и технический план подготовлены.",
            "planning": "План работ и задачи разработчика подготовлены.",
            "implementation": "Изменения реализованы, тесты разработчика выполнены.",
            "review": "REVIEW_RESULT: APPROVED\nБлокирующих замечаний нет.",
            "testing": "TEST_RESULT: PASSED\nАвтоматические проверки завершились успешно.",
            "release": "Итоговый отчёт подготовлен.",
        }

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            for definition in PROJECT_PIPELINE:
                self.assertEqual(dispatch_ready_project_steps(), 1)
                step = self.run.steps.get(key=definition.key)
                self.assertEqual(step.agent.slug, definition.agent_slug)
                self._complete(step, results[definition.key])

        self.run.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.SUCCEEDED)
        self.assertEqual(self.project.status, Project.Status.COMPLETED)
        self.assertEqual(self.run.steps.count(), len(PROJECT_PIPELINE))
        self.assertEqual(
            list(self.project.stages.values_list("status", flat=True)),
            [ProjectStage.Status.COMPLETED] * 8,
        )

    def test_review_without_explicit_approval_stops_pipeline(self):
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            for key in ("intake", "architecture", "planning", "implementation", "review"):
                self.assertEqual(dispatch_ready_project_steps(), 1)
                step = self.run.steps.get(key=key)
                result = (
                    "REVIEW_RESULT: CHANGES_REQUIRED\nОбнаружены блокирующие замечания."
                    if key == "review"
                    else f"Результат этапа {key}."
                )
                self._complete(step, result)

        self.run.refresh_from_db()
        self.project.refresh_from_db()
        review = self.run.steps.get(key="review")
        self.assertEqual(review.status, WorkflowStep.Status.FAILED)
        self.assertEqual(self.run.status, WorkflowRun.Status.FAILED)
        self.assertEqual(self.project.status, Project.Status.ON_HOLD)
        self.assertFalse(self.run.steps.filter(key="testing").exists())
        self.assertEqual(
            self.project.stages.get(number=7).status,
            ProjectStage.Status.BLOCKED,
        )

    def test_review_without_result_payload_fails_closed(self):
        reviewer = AgentProfile.objects.get(slug="reviewer")
        step = WorkflowStep.objects.create(
            run=self.run,
            agent=reviewer,
            key="review",
            title="Проверить изменения",
            sequence=50,
        )

        event = record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="DSH завершил ревью без отчёта.",
            external_id="review-missing-result",
        )

        step.refresh_from_db()
        self.run.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(event.event_type, "step.failed")
        self.assertEqual(step.status, WorkflowStep.Status.FAILED)
        self.assertEqual(self.run.status, WorkflowRun.Status.FAILED)
        self.assertEqual(self.project.status, Project.Status.ON_HOLD)
        self.assertFalse(self.run.steps.filter(key="release").exists())

    def test_qa_without_result_payload_fails_closed(self):
        tester = AgentProfile.objects.get(slug="tester")
        step = WorkflowStep.objects.create(
            run=self.run,
            agent=tester,
            key="testing",
            title="Проверить качество",
            sequence=60,
        )

        event = record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="DSH завершил QA без отчёта.",
            external_id="qa-missing-result",
        )

        step.refresh_from_db()
        self.run.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(event.event_type, "step.failed")
        self.assertEqual(step.status, WorkflowStep.Status.FAILED)
        self.assertEqual(self.run.status, WorkflowRun.Status.FAILED)
        self.assertEqual(self.project.status, Project.Status.ON_HOLD)

    def test_project_without_repository_dispatches_project_manager_to_create_one(self):
        project = self.project
        project.repository_url = ""
        project.save(update_fields=("repository_url",))
        run = self.run

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)

        step = run.steps.get(key="intake")
        self.assertEqual(step.agent.slug, "project-manager")
        self.assertEqual(enqueue.call_args.kwargs["repository_url"], "")
        self.assertTrue(enqueue.call_args.kwargs["create_repository"])
        self.assertEqual(enqueue.call_args.kwargs["project_id"], str(project.pk))
        self.assertEqual(enqueue.call_args.kwargs["project_name"], project.name)
        run.refresh_from_db()
        self.assertEqual(run.status, WorkflowRun.Status.RUNNING)

    def test_repository_created_event_persists_url_and_default_branch(self):
        project = self.project
        project.repository_url = ""
        project.save(update_fields=("repository_url",))
        run = self.run
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            self.assertEqual(dispatch_ready_project_steps(), 1)
        step = run.steps.get(key="intake")

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="repository.created",
            message="Создан приватный GitHub-репозиторий и README.md.",
            payload={
                "repository_url": "https://github.com/ogsvnv/project-without-repository",
                "ssh_url": "git@github.com:ogsvnv/project-without-repository.git",
                "default_branch": "master",
            },
            external_id="repository-created-1",
        )

        project.refresh_from_db()
        self.assertEqual(
            project.repository_url,
            "https://github.com/ogsvnv/project-without-repository",
        )
        self.assertEqual(project.default_branch, "master")

    def test_github_repository_urls_are_normalized_to_ssh(self):
        self.assertEqual(
            normalize_github_repository_url("https://github.com/owner/repository"),
            "git@github.com:owner/repository.git",
        )
        self.assertEqual(
            normalize_github_repository_url("ssh://git@github.com/owner/repository.git"),
            "git@github.com:owner/repository.git",
        )
        with self.assertRaises(ValueError):
            normalize_github_repository_url("https://gitlab.com/owner/repository")


class DshDispatchTests(TestCase):
    """Verify dispatch uses the isolated DSH queue."""

    def test_dispatch_sends_execution_to_dsh_queue(self):
        with patch("workflows.client.app.send_task") as send_task:
            send_task.return_value.id = "dsh-task-123"
            task_id = enqueue_dsh_execution(
                step_id="d8c5a9b5-5c1e-49a6-b0d8-bc37e5c7a25c",
                repository_url="git@github.com:owner/repository.git",
                base_branch="main",
                prompt="Implement the requested change.",
                model="example-model",
            )

        self.assertEqual(task_id, "dsh-task-123")
        self.assertEqual(send_task.call_args.kwargs["queue"], "dsh")
        self.assertEqual(
            send_task.call_args.args[0],
            "dsh_worker.tasks.execute_workflow_step",
        )
