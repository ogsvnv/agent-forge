"""Tests for project management and its eight persisted stages."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projects.models import Project, ProjectStage


class ProjectApiTests(TestCase):
    """Verify the project list and details are backed by PostgreSQL records."""

    def setUp(self):
        self.client.force_login(
            get_user_model().objects.create_superuser(
                username="project-admin", email="admin@example.com", password="test-pass-123"
            )
        )

    def test_project_creation_builds_eight_default_stages(self):
        project = Project.objects.create(
            name="Agent Forge",
            description="AI development company",
            repository_url="git@github.com:ogsvnv/agent-forge.git",
        )

        stages = list(project.stages.all())
        self.assertEqual(len(stages), 8)
        self.assertEqual([stage.number for stage in stages], list(range(1, 9)))
        self.assertEqual(stages[0].responsible_agent.slug, "project-manager")
        self.assertEqual(stages[1].responsible_agent.slug, "architect")
        self.assertEqual(stages[5].responsible_agent.slug, "developer")
        self.assertEqual(stages[7].responsible_agent.slug, "release")

    def test_project_creation_api_creates_project_and_eight_stages(self):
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
        self.assertEqual(len(payload["stages"]), 8)
        self.assertEqual(project.stages.count(), 8)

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
        self.assertEqual(project.stages.count(), 8)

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
        self.assertEqual(payload["projects"][0]["stages_total"], 8)
        self.assertEqual(payload["projects"][0]["stages_completed"], 0)

    def test_project_detail_returns_ordered_stages_and_responsible_agents(self):
        project = Project.objects.create(name="Agent Forge")
        project.stages.filter(number=1).update(status=ProjectStage.Status.COMPLETED)
        project.stages.filter(number=2).update(status=ProjectStage.Status.IN_PROGRESS)

        response = self.client.get(reverse("project-detail", kwargs={"project_id": project.pk}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["project"]
        self.assertEqual(payload["stages_completed"], 1)
        self.assertEqual([stage["number"] for stage in payload["stages"]], list(range(1, 9)))
        self.assertEqual(payload["stages"][0]["status"], ProjectStage.Status.COMPLETED)
        self.assertEqual(payload["stages"][0]["responsible_agent"]["slug"], "project-manager")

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
