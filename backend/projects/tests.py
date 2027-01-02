"""Tests for project management."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from workflows.models import WorkflowRun, WorkflowStep

from projects.models import Project, ProjectTask


class ProjectApiTests(TestCase):
    """Verify the project list and details are backed by PostgreSQL records."""

    def setUp(self):
        self.client.force_login(
            get_user_model().objects.create_superuser(
                username="project-admin", email="admin@example.com", password="test-pass-123"
            )
        )

    def test_project_creation_api_creates_project(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "  Agent Forge  ",
                "description": "AI development company",
                "repository_url": "https://github.com/ogsvnv/agent-forge",
                "default_branch": "develop",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        payload = response.json()["project"]
        project = Project.objects.get(pk=payload["id"])
        self.assertEqual(project.name, "Agent Forge")
        self.assertEqual(project.description, "AI development company")
        self.assertEqual(project.repository_url, "https://github.com/ogsvnv/agent-forge")
        self.assertEqual(project.default_branch, "develop")
        self.assertEqual(project.status, Project.Status.PLANNED)
        self.assertNotIn("stages", payload)

    def test_universal_project_creation_api_persists_context_without_github_workflow(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "project_type": "universal",
                "name": "Market research",
                "direction": "Исследования",
                "goal": "Оценить рынок онлайн-образования.",
                "expected_result": "Отчёт с оценкой рынка и рекомендациями.",
                "success_criteria": "Есть источники и проверяемые расчёты.",
                "initial_context": "Исследование для нового продукта.",
                "constraints": "Не использовать неподтверждённые цифры.",
                "reference_materials": "https://example.com/research",
                "instructions": "Ссылаться на первоисточники.",
                "team_member_ids": [],
                "startup_mode": "manual",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        payload = response.json()["project"]
        project = Project.objects.get(pk=payload["id"])
        self.assertEqual(project.project_type, Project.Type.UNIVERSAL)
        self.assertEqual(project.direction, "Исследования")
        self.assertEqual(project.goal, "Оценить рынок онлайн-образования.")
        self.assertEqual(project.expected_result, "Отчёт с оценкой рынка и рекомендациями.")
        self.assertEqual(payload["project_type_label"], "Универсальный")
        self.assertEqual(project.repository_url, "")
        self.assertFalse(WorkflowRun.objects.filter(project=project).exists())
        self.assertFalse(ProjectTask.objects.filter(project=project).exists())

    def test_universal_project_autostart_creates_and_dispatches_initial_task(self):
        position = AgentPosition.objects.create(name="Координатор проекта")
        employee = AgentProfile.objects.create(
            slug="project-coordinator",
            name="Координатор",
            initials="КР",
            role=position.name,
            position=position,
            is_hired=True,
            api_access_enabled=True,
            chat_api_token="startup-agent-token",
            user=get_user_model().objects.create_user(
                username="project-coordinator-agent",
                password="test-pass-123",
            ),
            duties="Организует выполнение проектов.",
            instructions="Сначала изучи все входные данные.",
        )
        data = {
            "project_type": "universal",
            "startup_mode": "auto",
            "responsible_employee_id": employee.slug,
            "team_member_ids": [],
            "name": "Market research",
            "direction": "Исследования",
            "description": "Анализ нового рынка.",
            "goal": "Оценить рынок онлайн-образования.",
            "expected_result": "Отчёт с оценкой рынка и рекомендациями.",
            "success_criteria": "Есть источники и проверяемые расчёты.",
            "initial_context": "Исследование для нового продукта.",
            "constraints": "Не использовать неподтверждённые цифры.",
            "reference_materials": "https://example.com/research",
            "instructions": "Ссылаться на первоисточники.",
        }

        with (
            patch("workflows.tasks.dispatch_project_workflows.delay") as dispatch,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                reverse("projects-list"),
                data=data,
                content_type="application/json",
            )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        project = Project.objects.get(pk=response.json()["project"]["id"])
        self.assertTrue(project.team_members.filter(pk=employee.pk).exists())
        task = ProjectTask.objects.get(project=project)
        self.assertEqual(task.executor, employee)
        self.assertEqual(task.position, position)
        self.assertIn("начало работы над проектом", task.description.lower())

        step = task.workflow_step
        self.assertEqual(step.status, WorkflowStep.Status.QUEUED)
        for value in (
            "Оценить рынок онлайн-образования.",
            "Отчёт с оценкой рынка и рекомендациями.",
            "Есть источники и проверяемые расчёты.",
            "Исследование для нового продукта.",
            "Не использовать неподтверждённые цифры.",
            "https://example.com/research",
            "Ссылаться на первоисточники.",
            "POST ",
            "/api/v1/tasks/",
            "Token startup-agent-token",
        ):
            self.assertIn(value, step.prompt)

        self.assertIsNone(step.run.project_id)
        self.assertFalse(WorkflowRun.objects.filter(project=project).exists())
        self.assertEqual(response.json()["startup_task"]["id"], task.pk)
        dispatch.assert_called_once_with()

    def test_universal_autostart_requires_an_api_enabled_responsible_employee(self):
        position = AgentPosition.objects.create(name="Координатор проекта")
        employee = AgentProfile.objects.create(
            slug="project-coordinator",
            name="Координатор",
            initials="КР",
            role=position.name,
            position=position,
            is_hired=True,
        )

        response = self.client.post(
            reverse("projects-list"),
            data={
                "project_type": "universal",
                "startup_mode": "auto",
                "responsible_employee_id": employee.slug,
                "name": "Research",
                "goal": "Изучить рынок.",
                "expected_result": "Отчёт.",
                "team_member_ids": [],
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.exists())
        self.assertFalse(ProjectTask.objects.exists())

    def test_universal_autostart_rejects_an_employee_with_an_active_assignment(self):
        position = AgentPosition.objects.create(name="Координатор проекта")
        employee = AgentProfile.objects.create(
            slug="project-coordinator",
            name="Координатор",
            initials="КР",
            role=position.name,
            position=position,
            is_hired=True,
            api_access_enabled=True,
            chat_api_token="startup-agent-token",
            user=get_user_model().objects.create_user(
                username="busy-project-coordinator",
                password="test-pass-123",
            ),
        )
        active_run = WorkflowRun.objects.create(title="Текущая работа")
        WorkflowStep.objects.create(
            run=active_run,
            agent=employee,
            key="active",
            title="Текущая задача",
            status=WorkflowStep.Status.QUEUED,
        )

        response = self.client.post(
            reverse("projects-list"),
            data={
                "project_type": "universal",
                "startup_mode": "auto",
                "responsible_employee_id": employee.slug,
                "name": "Research",
                "goal": "Изучить рынок.",
                "expected_result": "Отчёт.",
                "team_member_ids": [],
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertFalse(Project.objects.exists())
        self.assertFalse(ProjectTask.objects.exists())

    def test_universal_project_requires_goal_and_expected_result(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"project_type": "universal", "name": "Research"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.filter(name="Research").exists())

    def test_project_creation_api_defaults_empty_branch_to_main(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "Agent Forge",
                "repository_url": "git@github.com:owner/repository.git",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        self.assertEqual(response.json()["project"]["default_branch"], "main")

    def test_project_creation_api_rejects_blank_name(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "   ",
                "repository_url": "git@github.com:owner/repository.git",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.exists())

    def test_project_creation_api_allows_empty_github_repository(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"name": "Agent Forge"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        project = Project.objects.get(pk=response.json()["project"]["id"])
        self.assertEqual(project.repository_url, "")
        self.assertEqual(project.default_branch, "main")

    def test_project_creation_api_rejects_non_github_repository_url(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "Agent Forge",
                "repository_url": "https://gitlab.com/owner/repository",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.exists())

    def test_project_creation_creates_associated_workflow(self):
        with (
            patch("workflows.tasks.dispatch_project_workflows.delay") as dispatch,
            self.captureOnCommitCallbacks(execute=True),
        ):
            project = Project.objects.create(
                name="Workflow lifecycle",
                repository_url="git@github.com:owner/repository.git",
            )

        self.assertEqual(project.workflow_run.status, "queued")
        dispatch.assert_called_once_with()

    def test_project_creation_api_rejects_name_longer_than_model_limit(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"name": "x" * 161},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.exists())

    def test_project_list_returns_persisted_projects(self):
        project = Project.objects.create(name="Agent Forge")

        response = self.client.get(reverse("projects-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(len(payload["projects"]), 1)
        self.assertEqual(payload["projects"][0]["id"], str(project.pk))
        self.assertNotIn("stages_total", payload["projects"][0])

    def test_project_detail_returns_project_fields(self):
        project = Project.objects.create(name="Agent Forge")

        response = self.client.get(reverse("project-detail", kwargs={"project_id": project.pk}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["project"]
        self.assertEqual(payload["id"], str(project.pk))
        self.assertEqual(payload["name"], "Agent Forge")
        self.assertNotIn("stages", payload)

    def test_project_detail_returns_404_for_unknown_project(self):
        response = self.client.get(
            reverse(
                "project-detail",
                kwargs={"project_id": "00000000-0000-0000-0000-000000000000"},
            )
        )

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_project_manager_profile_is_seeded(self):
        self.assertTrue(AgentProfile.objects.filter(slug="project-manager").exists())

    def test_project_creation_stores_credentials_without_serializing_them(self):
        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "Agent Forge",
                "repository_url": "https://github.com/ogsvnv/agent-forge",
                "github_ssh_private_key": (
                    "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----"
                ),
                "github_token": "ghp_test_token",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        payload = response.json()["project"]
        self.assertNotIn("github_ssh_private_key", payload)
        self.assertNotIn("github_token", payload)
        self.assertTrue(payload["has_github_ssh_key"])
        self.assertTrue(payload["has_github_token"])
        project = Project.objects.get(pk=payload["id"])
        self.assertIn("BEGIN OPENSSH PRIVATE KEY", project.github_ssh_private_key)
        self.assertEqual(project.github_token, "ghp_test_token")
        self.assertTrue(project.has_github_credentials)

    def test_project_creation_rejects_oversized_ssh_key(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"name": "Agent Forge", "github_ssh_private_key": "x" * 8193},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.exists())

    def test_project_creation_assigns_only_selected_team_members(self):
        developer = AgentProfile.objects.create(
            slug="project-team-developer",
            name="Разработчик проекта",
            initials="РП",
            role="Developer",
            is_hired=True,
        )
        reviewer = AgentProfile.objects.create(
            slug="project-team-reviewer",
            name="Ревьюер проекта",
            initials="РВ",
            role="Reviewer",
            is_hired=True,
        )

        response = self.client.post(
            reverse("projects-list"),
            data={
                "name": "Project with custom team",
                "team_member_ids": [developer.slug],
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        project = Project.objects.get(pk=response.json()["project"]["id"])
        self.assertEqual(
            list(project.team_members.values_list("slug", flat=True)),
            [developer.slug],
        )
        self.assertEqual(
            response.json()["project"]["team_members"],
            [{"id": developer.slug, "name": developer.name, "role": developer.role}],
        )
        self.assertFalse(project.team_members.filter(pk=reviewer.pk).exists())

    def test_project_creation_rejects_unknown_team_members(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"name": "Invalid team", "team_member_ids": ["unknown-employee"]},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(Project.objects.filter(name="Invalid team").exists())

    def test_project_patch_updates_fields_and_credentials(self):
        project = Project.objects.create(
            name="Agent Forge",
            github_ssh_private_key="old-key",
            github_token="old-token",
        )

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={
                "name": "Agent Forge 2",
                "status": "active",
                "github_token": "new-token",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["project"]
        self.assertEqual(payload["name"], "Agent Forge 2")
        self.assertEqual(payload["status"], "active")
        project.refresh_from_db()
        self.assertEqual(project.github_token, "new-token")
        self.assertEqual(project.github_ssh_private_key, "old-key")

    def test_project_patch_updates_universal_context_fields(self):
        project = Project.objects.create(
            name="Research",
            project_type=Project.Type.UNIVERSAL,
            goal="Old goal",
        )

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={
                "goal": "New goal",
                "expected_result": "A decision-ready report",
                "constraints": "Use verifiable sources",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        project.refresh_from_db()
        self.assertEqual(project.goal, "New goal")
        self.assertEqual(project.expected_result, "A decision-ready report")
        self.assertEqual(project.constraints, "Use verifiable sources")

    def test_project_patch_empty_credential_clears_it(self):
        project = Project.objects.create(github_token="old-token")

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={"github_token": ""},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertFalse(response.json()["project"]["has_github_token"])
        project.refresh_from_db()
        self.assertEqual(project.github_token, "")

    def test_project_patch_rejects_invalid_status(self):
        project = Project.objects.create(name="Agent Forge")

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={"status": "unknown"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        project.refresh_from_db()
        self.assertEqual(project.status, Project.Status.PLANNED)

    def test_project_patch_requires_login(self):
        project = Project.objects.create(name="Agent Forge")
        self.client.logout()

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={"name": "Renamed"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_project_detail_replaces_team_members(self):
        first = AgentProfile.objects.create(
            slug="first-project-employee",
            name="Первый сотрудник",
            initials="ПС",
            role="Developer",
            is_hired=True,
        )
        second = AgentProfile.objects.create(
            slug="second-project-employee",
            name="Второй сотрудник",
            initials="ВС",
            role="Reviewer",
            is_hired=True,
        )
        project = Project.objects.create(name="Team update project")
        project.team_members.add(first)

        response = self.client.patch(
            reverse("project-detail", kwargs={"project_id": project.pk}),
            data={"team_member_ids": [second.slug]},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        project.refresh_from_db()
        self.assertEqual(
            list(project.team_members.values_list("slug", flat=True)),
            [second.slug],
        )
        self.assertEqual(
            [agent["id"] for agent in response.json()["project"]["team_members"]],
            [second.slug],
        )


class ProjectApiAuthenticationTests(TestCase):
    """Ensure project data is not exposed to anonymous browser sessions."""

    def test_project_list_requires_login(self):
        response = self.client.get(reverse("projects-list"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_project_creation_requires_login(self):
        response = self.client.post(
            reverse("projects-list"),
            data={"name": "Private project"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
