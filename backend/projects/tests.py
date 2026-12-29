"""Tests for project management."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projects.models import Project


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
