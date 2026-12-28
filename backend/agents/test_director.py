"""Tests for director scheduling and initial project-task orchestration."""

from datetime import timedelta
from http import HTTPStatus
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from agents.models import AgentPosition, AgentProfile
from agents.tasks import run_director_cycle
from projects.models import Project, ProjectTask
from workflows.events import record_workflow_event
from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep


class DirectorOrchestrationTests(TestCase):
    """Verify due cycles create one task and reuse the project's intake workflow."""

    def setUp(self):
        self.director = AgentProfile.objects.get(slug="director")
        self.manager_position = AgentPosition.objects.get(workflow_key="project-manager")
        self.manager = AgentProfile.objects.get(slug="project-manager")
        self.manager.position = self.manager_position
        self.manager.role = self.manager_position.name
        self.manager.is_hired = True
        self.manager.is_active = True
        self.manager.is_on_vacation = False
        self.manager.save(
            update_fields=("position", "role", "is_hired", "is_active", "is_on_vacation")
        )

    def _run_cycle(self):
        return run_director_cycle.run()

    def test_director_creates_and_dispatches_one_project_manager_task(self):
        project = Project.objects.create(name="Новый проект", description="Описание проекта.")

        with patch("workflows.orchestration._dispatch_step", return_value=True) as dispatch:
            with self.captureOnCommitCallbacks(execute=True):
                result = self._run_cycle()

        self.assertEqual(result["created"], 1)
        self.assertEqual(ProjectTask.objects.filter(project=project).count(), 1)
        task = ProjectTask.objects.get(project=project)
        self.assertEqual(task.title, "Приём и уточнение задачи")
        self.assertEqual(task.executor, self.manager)
        self.assertEqual(task.position, self.manager_position)
        self.assertEqual(task.workflow_step.key, "intake")
        self.assertEqual(task.status, ProjectTask.Status.PENDING)
        dispatch.assert_called_once_with(str(task.workflow_step_id))

    def test_director_reuses_an_existing_intake_step_without_duplicate_execution(self):
        project = Project.objects.create(name="Проект с уже запущенным workflow")
        run = WorkflowRun.objects.get(project=project)
        step = WorkflowStep.objects.create(
            run=run,
            agent=self.manager,
            key="intake",
            title="Приём и уточнение задачи",
            sequence=10,
            status=WorkflowStep.Status.RUNNING,
        )

        with patch("workflows.orchestration._dispatch_step") as dispatch:
            result = self._run_cycle()

        self.assertEqual(result["created"], 1)
        task = ProjectTask.objects.get(project=project)
        self.assertEqual(task.workflow_step, step)
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)
        dispatch.assert_not_called()
        self.assertEqual(run.steps.count(), 1)

    def test_task_status_tracks_workflow_events(self):
        project = Project.objects.create(name="Проект для синхронизации")
        with patch("workflows.orchestration._dispatch_step", return_value=True):
            with self.captureOnCommitCallbacks(execute=True):
                self._run_cycle()
        task = ProjectTask.objects.get(project=project)
        step_id = task.workflow_step_id

        record_workflow_event(
            step_id=step_id,
            source=WorkflowEvent.Source.CELERY,
            event_type="task.started",
            message="Менеджер начал работу.",
        )
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)

        record_workflow_event(
            step_id=step_id,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Менеджер завершил работу.",
            payload={"result": "Требования уточнены."},
        )
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.COMPLETED)

    def test_director_respects_configured_interval(self):
        project = Project.objects.create(name="Проект с отложенным запуском")
        self.director.director_last_run_at = timezone.now() - timedelta(minutes=14)
        self.director.save(update_fields=("director_last_run_at",))

        result = self._run_cycle()

        self.assertEqual(result, {"skipped": True, "reason": "not_due"})
        self.assertFalse(ProjectTask.objects.filter(project=project).exists())

    def test_director_does_not_run_when_disabled(self):
        project = Project.objects.create(name="Проект при отключённом директоре")
        self.director.director_enabled = False
        self.director.save(update_fields=("director_enabled",))

        result = self._run_cycle()

        self.assertEqual(result, {"skipped": True, "reason": "disabled"})
        self.assertFalse(ProjectTask.objects.filter(project=project).exists())
        self.director.refresh_from_db()
        self.assertIsNone(self.director.director_last_run_at)

    def test_projects_without_an_available_manager_are_retried_later(self):
        project = Project.objects.create(name="Проект без менеджера")
        self.manager.is_hired = False
        self.manager.save(update_fields=("is_hired",))

        result = self._run_cycle()

        self.assertEqual(result["created"], 0)
        self.assertFalse(ProjectTask.objects.filter(project=project).exists())
        run = WorkflowRun.objects.get(project=project)
        self.assertEqual(run.status, WorkflowRun.Status.WAITING)

    def test_completed_and_cancelled_projects_are_ignored(self):
        completed = Project.objects.create(
            name="Завершённый",
            status=Project.Status.COMPLETED,
        )
        cancelled = Project.objects.create(
            name="Отменённый",
            status=Project.Status.CANCELLED,
        )

        result = self._run_cycle()

        self.assertEqual(result["created"], 0)
        self.assertFalse(ProjectTask.objects.filter(project__in=(completed, cancelled)).exists())


class DirectorProfileSettingsApiTests(TestCase):
    """Verify director-only automation settings can be configured safely."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="director-admin",
            email="director-admin@example.com",
            password="test-pass-123",
        )
        self.client.force_login(user)

    def test_director_interval_and_enabled_flag_can_be_updated(self):
        director = AgentProfile.objects.get(slug="director")

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": director.slug}),
            data={"director_interval_minutes": 30, "director_enabled": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        director.refresh_from_db()
        self.assertEqual(director.director_interval_minutes, 30)
        self.assertFalse(director.director_enabled)
        self.assertEqual(response.json()["agent"]["director_interval_minutes"], 30)
        self.assertFalse(response.json()["agent"]["director_enabled"])

    def test_director_interval_must_be_between_one_and_1440_minutes(self):
        director = AgentProfile.objects.get(slug="director")

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": director.slug}),
            data={"director_interval_minutes": 0},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_non_director_cannot_change_director_automation_settings(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": "developer"}),
            data={"director_interval_minutes": 30},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_director_enabled_setting_rejects_non_boolean_value(self):
        director = AgentProfile.objects.get(slug="director")

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": director.slug}),
            data={"director_enabled": "sometimes"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        director.refresh_from_db()
        self.assertTrue(director.director_enabled)
