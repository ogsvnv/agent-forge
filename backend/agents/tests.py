"""Tests for employee profiles, hiring, and personal tasks."""

from http import HTTPStatus

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
from django.urls import reverse
from workflows.models import WorkflowEvent, WorkflowRun, WorkflowStep

from agents.models import AgentPosition, AgentProfile, AgentTask


class AgentDirectoryApiTests(TestCase):
    """Verify employee profiles and tasks are persisted and authenticated."""

    def setUp(self):
        self.client.force_login(
            get_user_model().objects.create_superuser(
                username="agents-admin",
                email="agents@example.com",
                password="test-pass-123",
            )
        )
        self.agent = AgentProfile.objects.get(slug="developer")

    def _patch_multipart(self, agent_slug, data):
        # Client.patch() does not encode dict data as multipart, so build the
        # body manually like a browser FormData submission would.
        return self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": agent_slug}),
            data=encode_multipart(BOUNDARY, data),
            content_type=MULTIPART_CONTENT,
        )

    def test_director_is_included_in_default_employee_directory(self):
        director = AgentProfile.objects.get(slug="director")

        self.assertEqual(director.name, "Директор")
        self.assertEqual(director.role, "Директор компании")
        self.assertTrue(director.duties)
        self.assertTrue(director.instructions)
        self.assertFalse(director.is_hired)
        self.assertFalse(AgentProfile.objects.filter(slug="hr").exists())

    def test_agent_list_returns_director_and_hired_employees(self):
        AgentTask.objects.create(agent=self.agent, title="Добавить endpoint")

        response = self.client.get(reverse("agents-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual([item["id"] for item in payload["agents"]], ["director"])
        director = payload["agents"][0]
        self.assertEqual(director["tasks_count"], 0)
        self.assertTrue(director["duties"])
        self.assertTrue(director["instructions"])
        self.assertFalse(director["is_hired"])
        self.assertEqual(director["avatar_url"], "")

    def test_hired_employee_is_added_to_directory(self):
        self.client.post(
            reverse("agents-list"),
            data={"name": "Data Engineer", "role": "Инженер данных"},
        )

        response = self.client.get(reverse("agents-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        employee_ids = {item["id"] for item in response.json()["agents"]}
        self.assertEqual(employee_ids, {"director", "data-engineer"})

    def test_hire_employee_saves_name_role_and_markdown_instructions(self):
        response = self.client.post(
            reverse("agents-list"),
            data={
                "name": "Data Engineer",
                "role": "Инженер данных",
                "instructions": "# Data Engineer\n\nПоддерживай ETL-процессы.",
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        employee = AgentProfile.objects.get(slug="data-engineer")
        self.assertEqual(employee.name, "Data Engineer")
        self.assertEqual(employee.role, "Инженер данных")
        self.assertEqual(employee.position.name, "Инженер данных")
        self.assertIsNone(employee.position.workflow_key)
        self.assertIn("# Data Engineer", employee.instructions)
        self.assertTrue(employee.is_hired)
        self.assertEqual(response.json()["agent"]["id"], "data-engineer")

    def test_position_dictionary_contains_standard_workflow_roles(self):
        response = self.client.get(reverse("agent-positions"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        positions = response.json()["positions"]
        developer = next(item for item in positions if item["workflow_key"] == "developer")
        self.assertEqual(developer["name"], "Python-разработчик")

    def test_hiring_standard_position_links_employee_to_workflow_role(self):
        response = self.client.post(
            reverse("agents-list"),
            data={"name": "Ivan Developer", "role": "Python-разработчик"},
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        employee = AgentProfile.objects.get(slug="ivan-developer")
        self.assertEqual(employee.position.workflow_key, "developer")
        self.assertEqual(response.json()["agent"]["position_workflow_key"], "developer")

    def test_position_dictionary_reuses_names_case_insensitively(self):
        position = AgentPosition.objects.get(workflow_key="reviewer")
        response = self.client.post(
            reverse("agents-list"),
            data={"name": "Developer Two", "role": position.name.upper()},
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        employee = AgentProfile.objects.get(slug="developer-two")
        self.assertEqual(employee.position_id, position.pk)
        self.assertEqual(AgentPosition.objects.filter(name__iexact=position.name).count(), 1)

    def test_hire_employee_accepts_png_avatar(self):
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"\x89PNG\r\n\x1a\n" + b"0" * 24,
            content_type="image/png",
        )

        response = self.client.post(
            reverse("agents-list"),
            data={
                "name": "Avatar Employee",
                "role": "Специалист",
                "instructions": "# Инструкция",
                "avatar": avatar,
            },
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        employee = AgentProfile.objects.get(slug="avatar-employee")
        self.assertTrue(employee.avatar.name.startswith("employee-avatars/"))
        self.assertTrue(response.json()["agent"]["avatar_url"].endswith(".png"))

    def test_hire_employee_rejects_non_image_avatar(self):
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"not-an-image",
            content_type="image/png",
        )
        response = self.client.post(
            reverse("agents-list"),
            data={"name": "Bad Avatar", "role": "Специалист", "avatar": avatar},
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(AgentProfile.objects.filter(name="Bad Avatar").exists())

    def test_hire_employee_rejects_missing_name_or_role(self):
        response = self.client.post(
            reverse("agents-list"),
            data={"name": "Без должности"},
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(AgentProfile.objects.filter(name="Без должности").exists())

    def test_dismiss_employee_deletes_profile_tasks_workflow_history_and_avatar(self):
        avatar = SimpleUploadedFile(
            "dismissed.png",
            b"\x89PNG\r\n\x1a\n" + b"0" * 24,
            content_type="image/png",
        )
        hire_response = self.client.post(
            reverse("agents-list"),
            data={
                "name": "Dismissed Engineer",
                "role": "Инженер",
                "avatar": avatar,
            },
        )
        self.assertEqual(hire_response.status_code, HTTPStatus.CREATED)
        employee = AgentProfile.objects.get(slug="dismissed-engineer")
        avatar_name = employee.avatar.name
        avatar_storage = employee.avatar.storage
        task = AgentTask.objects.create(agent=employee, title="Личная задача")
        run = WorkflowRun.objects.create(title="История сотрудника")
        step = WorkflowStep.objects.create(
            run=run,
            agent=employee,
            key="custom-work",
            title="Выполнить поручение",
            status=WorkflowStep.Status.SUCCEEDED,
        )
        event = WorkflowEvent.objects.create(
            step=step,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Задача завершена.",
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                reverse("agent-detail", kwargs={"agent_slug": employee.slug})
            )

        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        self.assertFalse(AgentProfile.objects.filter(pk=employee.pk).exists())
        self.assertFalse(AgentTask.objects.filter(pk=task.pk).exists())
        self.assertFalse(WorkflowStep.objects.filter(pk=step.pk).exists())
        self.assertFalse(WorkflowEvent.objects.filter(pk=event.pk).exists())
        self.assertFalse(avatar_storage.exists(avatar_name))

    def test_dismissal_is_rejected_while_employee_has_active_workflow(self):
        self.client.post(
            reverse("agents-list"),
            data={"name": "Busy Engineer", "role": "Инженер"},
        )
        employee = AgentProfile.objects.get(slug="busy-engineer")
        run = WorkflowRun.objects.create(title="Активная работа")
        WorkflowStep.objects.create(
            run=run,
            agent=employee,
            key="active-work",
            title="Работа ещё выполняется",
            status=WorkflowStep.Status.RUNNING,
        )

        response = self.client.delete(reverse("agent-detail", kwargs={"agent_slug": employee.slug}))

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(AgentProfile.objects.filter(pk=employee.pk).exists())

    def test_system_employee_cannot_be_dismissed(self):
        director = AgentProfile.objects.get(slug="director")

        response = self.client.delete(reverse("agent-detail", kwargs={"agent_slug": director.slug}))

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)
        self.assertTrue(AgentProfile.objects.filter(pk=director.pk).exists())

    def test_employee_can_take_and_return_from_vacation(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"is_on_vacation": True},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertTrue(self.agent.is_on_vacation)
        self.assertTrue(response.json()["agent"]["is_on_vacation"])
        self.assertIn("Текущее задание завершится", response.json()["detail"])

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"is_on_vacation": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.is_on_vacation)
        self.assertFalse(response.json()["agent"]["is_on_vacation"])

    def test_api_access_is_disabled_by_default(self):
        response = self.client.get(reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertFalse(response.json()["agent"]["api_access_enabled"])

    def test_enabling_api_access_issues_private_token_and_service_user(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"api_access_enabled": True},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertTrue(self.agent.api_access_enabled)
        self.assertTrue(self.agent.chat_api_token)
        self.assertEqual(len(self.agent.chat_api_token), 43)
        self.assertIsNotNone(self.agent.user_id)
        self.assertFalse(self.agent.user.has_usable_password())
        self.assertTrue(response.json()["agent"]["api_access_enabled"])
        self.assertNotIn("chat_api_token", response.json()["agent"])

    def test_disabling_api_access_revokes_existing_token(self):
        self.agent.api_access_enabled = True
        self.agent.chat_api_token = "previous-token"
        self.agent.save(update_fields=("api_access_enabled", "chat_api_token"))

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"api_access_enabled": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.api_access_enabled)
        self.assertEqual(self.agent.chat_api_token, "")

    def test_api_access_rejects_non_boolean_value(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"api_access_enabled": "yes"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.api_access_enabled)

    def test_vacation_api_rejects_non_boolean_value(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"is_on_vacation": "yes"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.is_on_vacation)

    def test_director_profile_can_be_edited(self):
        director = AgentProfile.objects.get(slug="director")

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": director.slug}),
            data={
                "name": "Главный директор",
                "duties": "Руководит всей компанией.",
                "instructions": "# Директор\n\nПланирует работу команды.",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        director.refresh_from_db()
        self.assertEqual(director.name, "Главный директор")
        self.assertEqual(director.initials, "ГД")
        self.assertEqual(director.duties, "Руководит всей компанией.")
        self.assertIn("# Директор", director.instructions)
        self.assertEqual(response.json()["agent"]["name"], "Главный директор")

    def test_employee_profile_can_change_position_by_id(self):
        position = AgentPosition.objects.get(workflow_key="reviewer")

        response = self._patch_multipart(self.agent.slug, {"position_id": str(position.pk)})

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.position_id, position.pk)
        self.assertEqual(self.agent.role, position.name)
        self.assertEqual(response.json()["agent"]["position_workflow_key"], "reviewer")

    def test_employee_profile_can_create_new_position_by_role(self):
        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"role": "Новый специалист"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.role, "Новый специалист")
        self.assertEqual(self.agent.position.name, "Новый специалист")
        self.assertIsNone(self.agent.position.workflow_key)

    def test_employee_profile_avatar_can_be_replaced_and_removed(self):
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"\x89PNG\r\n\x1a\n" + b"0" * 24,
            content_type="image/png",
        )

        response = self._patch_multipart(self.agent.slug, {"avatar": avatar})

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        avatar_name = self.agent.avatar.name
        avatar_storage = self.agent.avatar.storage
        self.assertTrue(avatar_name.startswith("employee-avatars/"))
        self.assertTrue(response.json()["agent"]["avatar_url"].endswith(".png"))

        with self.captureOnCommitCallbacks(execute=True):
            response = self._patch_multipart(self.agent.slug, {"remove_avatar": "true"})

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.avatar)
        self.assertEqual(self.agent.avatar_url, "")
        self.assertEqual(response.json()["agent"]["avatar_url"], "")
        self.assertFalse(avatar_storage.exists(avatar_name))

    def test_profile_edit_rejects_bad_avatar(self):
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"not-an-image",
            content_type="image/png",
        )

        response = self._patch_multipart(self.agent.slug, {"avatar": avatar})

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.agent.refresh_from_db()
        self.assertFalse(self.agent.avatar)

    def test_profile_edit_rejects_unknown_position_and_empty_name(self):
        response = self._patch_multipart(self.agent.slug, {"position_id": "999999"})
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"name": "   "},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

    def test_profile_edit_accepts_urlencoded_patch(self):
        position = AgentPosition.objects.get(workflow_key="reviewer")

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data=f"position_id={position.pk}",
            content_type="application/x-www-form-urlencoded",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.agent.refresh_from_db()
        self.assertEqual(self.agent.position_id, position.pk)
        self.assertEqual(self.agent.role, position.name)

    def test_rejected_profile_edit_does_not_create_position(self):
        avatar = SimpleUploadedFile(
            "avatar.png",
            b"not-an-image",
            content_type="image/png",
        )
        positions_before = AgentPosition.objects.count()

        response = self._patch_multipart(
            self.agent.slug, {"role": "Должность-сирота", "avatar": avatar}
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(AgentPosition.objects.count(), positions_before)
        self.assertFalse(AgentPosition.objects.filter(name="Должность-сирота").exists())

        response = self.client.patch(
            reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}),
            data={"role": "Должность-сирота", "duties": "x" * 50001},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(AgentPosition.objects.count(), positions_before)

    def test_agent_detail_returns_profile_and_tasks(self):
        task = AgentTask.objects.create(
            agent=self.agent,
            title="Добавить API",
            description="Реализовать REST endpoint.",
        )

        response = self.client.get(reverse("agent-detail", kwargs={"agent_slug": self.agent.slug}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["agent"]
        self.assertEqual(payload["id"], "developer")
        self.assertEqual(payload["tasks"][0]["id"], task.pk)
        self.assertEqual(payload["tasks"][0]["status"], AgentTask.Status.PENDING)

    def test_employee_can_receive_a_task(self):
        response = self.client.post(
            reverse("agent-task-list", kwargs={"agent_slug": self.agent.slug}),
            data={"title": "Реализовать каталог", "description": "Добавить страницы."},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = AgentTask.objects.get(agent=self.agent)
        self.assertEqual(task.title, "Реализовать каталог")
        self.assertEqual(task.status, AgentTask.Status.PENDING)
        self.assertEqual(response.json()["task"]["description"], "Добавить страницы.")

    def test_task_creation_rejects_blank_title(self):
        response = self.client.post(
            reverse("agent-task-list", kwargs={"agent_slug": self.agent.slug}),
            data={"title": "   "},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(AgentTask.objects.exists())

    def test_task_status_can_be_updated(self):
        task = AgentTask.objects.create(agent=self.agent, title="Проверить изменения")

        response = self.client.patch(
            reverse(
                "agent-task-detail",
                kwargs={"agent_slug": self.agent.slug, "task_id": task.pk},
            ),
            data={"status": AgentTask.Status.IN_PROGRESS},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.status, AgentTask.Status.IN_PROGRESS)

    def test_task_cannot_be_changed_through_another_employee(self):
        task = AgentTask.objects.create(agent=self.agent, title="Личная задача")
        director = AgentProfile.objects.get(slug="director")

        response = self.client.patch(
            reverse(
                "agent-task-detail",
                kwargs={"agent_slug": director.slug, "task_id": task.pk},
            ),
            data={"status": AgentTask.Status.COMPLETED},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)
        task.refresh_from_db()
        self.assertEqual(task.status, AgentTask.Status.PENDING)

    def test_anonymous_user_cannot_access_employee_directory(self):
        self.client.logout()

        response = self.client.get(reverse("agents-list"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_anonymous_user_cannot_access_position_dictionary(self):
        self.client.logout()

        response = self.client.get(reverse("agent-positions"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
