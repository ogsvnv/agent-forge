"""Tests for company-wide tasks and position-based assignment."""

from http import HTTPStatus

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projects.models import Project, ProjectTask
from workflows.models import WorkflowRun, WorkflowStep


class ProjectTaskApiTests(TestCase):
    """Verify task CRUD and required position-based executor assignment."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="task-admin",
            email="task-admin@example.com",
            password="test-pass-123",
        )
        self.client.force_login(user)
        self.position = AgentPosition.objects.create(name="Специалист по задачам")
        self.other_position = AgentPosition.objects.create(name="Другая должность")
        self.executor = AgentProfile.objects.create(
            slug="task-specialist",
            name="Исполнитель",
            initials="ИС",
            role=self.position.name,
            position=self.position,
            is_hired=True,
        )
        self.other_executor = AgentProfile.objects.create(
            slug="task-other",
            name="Другой сотрудник",
            initials="ДС",
            role=self.other_position.name,
            position=self.other_position,
            is_hired=True,
        )

    def _create_task(self, **overrides):
        payload = {
            "title": "Подготовить отчёт",
            "description": "Собрать результаты работы.",
            "position_id": self.position.pk,
            "executor_id": self.executor.slug,
        }
        payload.update(overrides)
        return self.client.post(
            reverse("project-task-list"),
            data=payload,
            content_type="application/json",
        )

    def test_create_task_requires_an_executor_and_position(self):
        response = self.client.post(
            reverse("project-task-list"),
            data={"title": "Новая задача"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_create_task_assigns_employee_from_selected_position(self):
        project = Project.objects.create(name="Тестовый проект")

        response = self._create_task(project_id=str(project.pk))

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        self.assertEqual(task.title, "Подготовить отчёт")
        self.assertEqual(task.position, self.position)
        self.assertEqual(task.executor, self.executor)
        self.assertEqual(task.project, project)
        self.assertEqual(response.json()["task"]["executor"]["id"], self.executor.slug)

    def test_create_task_rejects_employee_from_another_position(self):
        response = self._create_task(executor_id=self.other_executor.slug)

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_create_task_rejects_unavailable_employee(self):
        self.executor.is_on_vacation = True
        self.executor.save(update_fields=("is_on_vacation",))

        response = self._create_task()

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_task_options_group_employees_by_position(self):
        response = self.client.get(reverse("project-task-options"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        positions = response.json()["positions"]
        self.assertEqual(len(positions), 2)
        self.assertEqual(positions[0]["id"], self.other_position.pk)
        self.assertEqual(positions[1]["employees"][0]["id"], self.executor.slug)

    def test_task_list_returns_project_and_executor(self):
        project = Project.objects.create(name="Проект списка")
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            title="Проверить API",
        )

        response = self.client.get(reverse("project-task-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["tasks"]
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["id"], task.pk)
        self.assertEqual(payload[0]["project"]["name"], project.name)
        self.assertEqual(payload[0]["position"]["name"], self.position.name)
        self.assertEqual(payload[0]["executor"]["name"], self.executor.name)

    def test_task_status_can_be_updated(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Проверить статус",
        )

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"status": ProjectTask.Status.IN_PROGRESS},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)

    def test_task_executor_can_only_be_changed_with_matching_position(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Переназначить",
        )

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={
                "position_id": self.other_position.pk,
                "executor_id": self.other_executor.slug,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.position, self.other_position)
        self.assertEqual(task.executor, self.other_executor)

    def test_task_cannot_be_assigned_to_an_employee_who_was_dismissed(self):
        task_response = self._create_task()
        self.assertEqual(task_response.status_code, HTTPStatus.CREATED)

        response = self.client.delete(
            reverse("agent-detail", kwargs={"agent_slug": self.executor.slug})
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(AgentProfile.objects.filter(pk=self.executor.pk).exists())

    def test_workflow_managed_task_cannot_be_manually_changed_or_deleted(self):
        project = Project.objects.create(name="Управляемый workflow проект")
        run = WorkflowRun.objects.get(project=project)
        step = WorkflowStep.objects.create(
            run=run,
            agent=self.executor,
            key="intake",
            title="Приём и уточнение задачи",
        )
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            workflow_step=step,
            title="Связанная задача",
        )

        update_response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"status": ProjectTask.Status.COMPLETED},
            content_type="application/json",
        )
        delete_response = self.client.delete(
            reverse("project-task-detail", kwargs={"task_id": task.pk})
        )

        self.assertEqual(update_response.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(delete_response.status_code, HTTPStatus.CONFLICT)
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.PENDING)
        self.assertEqual(task.workflow_step, step)

    def test_task_can_be_deleted(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Удалить",
        )

        response = self.client.delete(reverse("project-task-detail", kwargs={"task_id": task.pk}))

        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        self.assertFalse(ProjectTask.objects.filter(pk=task.pk).exists())

    def test_anonymous_user_cannot_access_tasks(self):
        self.client.logout()

        response = self.client.get(reverse("project-task-list"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
