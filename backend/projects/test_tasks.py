"""Tests for company-wide tasks and position-based assignment."""

from http import HTTPStatus

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projects.models import Project, ProjectTask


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

    def test_task_list_supports_status_filter_and_optional_pagination(self):
        pending_tasks = [
            ProjectTask.objects.create(
                position=self.position,
                executor=self.executor,
                title=f"Ожидающая задача {index}",
            )
            for index in range(2)
        ]
        ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Завершённая задача",
            status=ProjectTask.Status.COMPLETED,
        )

        response = self.client.get(
            reverse("project-task-list"),
            {"status": ProjectTask.Status.PENDING, "page": "1", "page_size": "1"},
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(len(payload["tasks"]), 1)
        self.assertIn(payload["tasks"][0]["id"], [task.pk for task in pending_tasks])
        self.assertEqual(
            payload["pagination"],
            {
                "page": 1,
                "page_size": 1,
                "total": 2,
                "pages": 2,
                "has_next": True,
                "has_previous": False,
            },
        )

    def test_task_list_rejects_invalid_status_and_pagination(self):
        cases = (
            ({"status": "unknown"}, HTTPStatus.BAD_REQUEST),
            ({"page": "zero"}, HTTPStatus.BAD_REQUEST),
            ({"page_size": "101"}, HTTPStatus.BAD_REQUEST),
            ({"page": "2", "page_size": "1"}, HTTPStatus.NOT_FOUND),
        )
        for params, expected_status in cases:
            with self.subTest(params=params):
                response = self.client.get(reverse("project-task-list"), params)
                self.assertEqual(response.status_code, expected_status)

    def test_task_detail_returns_task_by_id(self):
        project = Project.objects.create(name="Проект карточки")
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            title="Прочитать задачу",
            description="Подробности задачи.",
        )

        response = self.client.get(
            reverse("project-task-detail", kwargs={"task_id": task.pk})
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["task"]
        self.assertEqual(payload["id"], task.pk)
        self.assertEqual(payload["title"], task.title)
        self.assertEqual(payload["description"], task.description)
        self.assertEqual(payload["project"]["id"], str(project.pk))
        self.assertEqual(payload["position"]["id"], self.position.pk)
        self.assertEqual(payload["executor"]["id"], self.executor.slug)
        self.assertEqual(payload["status"], task.status)

    def test_task_detail_returns_404_for_unknown_id(self):
        response = self.client.get(
            reverse("project-task-detail", kwargs={"task_id": 999999})
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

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

        detail_response = self.client.get(
            reverse("project-task-detail", kwargs={"task_id": 1})
        )
        self.assertEqual(detail_response.status_code, HTTPStatus.UNAUTHORIZED)
