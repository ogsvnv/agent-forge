"""Tests for the project workflow task API."""

import json
from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from workflows.models import WorkflowTask

from projects.models import Project


class WorkflowTaskApiTests(TestCase):
    """Verify workflow task creation, listing, and queued-only editing."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="workflow-task-admin",
            email="workflow-task-admin@example.com",
            password="test-pass-123",
        )
        self.client.force_login(user)
        self.agent = AgentProfile.objects.create(
            slug="workflow-developer",
            name="Разработчик",
            initials="РЗ",
            role="Developer",
            is_hired=True,
        )
        self.other_agent = AgentProfile.objects.create(
            slug="workflow-reviewer",
            name="Ревьюер",
            initials="РВ",
            role="Reviewer",
            is_hired=True,
        )
        self.project = Project.objects.create(name="Workflow tasks project")
        self.project.team_members.set([self.agent, self.other_agent])
        self.list_url = reverse("project-workflow-tasks", args=(self.project.pk,))

    def post(self, url, payload):
        # Celery runs eagerly in tests; keep dispatch from touching the
        # broker and marking freshly created tasks failed.
        with patch("workflows.tasks.dispatch_project_workflows"):
            return self.client.post(
                url,
                data=json.dumps(payload),
                content_type="application/json",
            )

    def patch(self, url, payload):
        return self.client.patch(
            url,
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_create_workflow_task(self):
        response = self.post(
            self.list_url,
            {
                "title": "Implement feature",
                "description": "Build it.",
                "agent_id": "workflow-developer",
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        payload = response.json()["task"]
        self.assertEqual(payload["title"], "Implement feature")
        self.assertEqual(payload["status"], WorkflowTask.Status.QUEUED)
        self.assertEqual(payload["agent"]["id"], "workflow-developer")
        self.assertEqual(payload["dependencies"], [])

    def test_create_rejects_employee_outside_project_team(self):
        outsider = AgentProfile.objects.create(
            slug="workflow-outsider",
            name="Внешний сотрудник",
            initials="ВС",
            role="QA",
            is_hired=True,
        )
        response = self.post(
            self.list_url,
            {"title": "Outsider task", "agent_id": outsider.slug},
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(WorkflowTask.objects.filter(title="Outsider task").exists())

    def test_create_requires_agent_and_title(self):
        response = self.post(self.list_url, {"agent_id": "workflow-developer"})
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

        response = self.post(self.list_url, {"title": "No agent"})
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)

        response = self.post(
            self.list_url,
            {"title": "Unknown agent", "agent_id": "nobody"},
        )
        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)

    def test_create_with_dependency(self):
        first = self.post(
            self.list_url,
            {"title": "Foundation", "agent_id": "workflow-developer"},
        ).json()["task"]
        response = self.post(
            self.list_url,
            {
                "title": "On top",
                "agent_id": "workflow-reviewer",
                "dependencies": [first["id"]],
            },
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        self.assertEqual(
            [dependency["id"] for dependency in response.json()["task"]["dependencies"]],
            [first["id"]],
        )

    def test_create_rejects_second_active_task_for_same_agent(self):
        self.post(
            self.list_url,
            {"title": "First", "agent_id": "workflow-developer"},
        )
        response = self.post(
            self.list_url,
            {"title": "Second", "agent_id": "workflow-developer"},
        )
        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)

    def test_list_returns_project_tasks_only(self):
        self.post(
            self.list_url,
            {"title": "In project", "agent_id": "workflow-developer"},
        )
        other_project = Project.objects.create(name="Other project")
        WorkflowTask.objects.create(
            project=other_project,
            agent=self.other_agent,
            title="Elsewhere",
        )
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(
            [task["title"] for task in response.json()["tasks"]],
            ["In project"],
        )

    def test_patch_rejects_employee_outside_project_team(self):
        task = self.post(
            self.list_url,
            {"title": "Editable", "agent_id": "workflow-developer"},
        ).json()["task"]
        outsider = AgentProfile.objects.create(
            slug="workflow-outsider-patch",
            name="Внешний сотрудник",
            initials="ВС",
            role="QA",
            is_hired=True,
        )
        detail_url = reverse(
            "project-workflow-task-detail",
            args=(self.project.pk, task["id"]),
        )

        response = self.patch(detail_url, {"agent_id": outsider.slug})

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        task_record = WorkflowTask.objects.get(pk=task["id"])
        self.assertEqual(task_record.agent, self.agent)

    def test_patch_queued_task(self):
        task = self.post(
            self.list_url,
            {"title": "Editable", "agent_id": "workflow-developer"},
        ).json()["task"]
        detail_url = reverse(
            "project-workflow-task-detail",
            args=(self.project.pk, task["id"]),
        )
        response = self.patch(
            detail_url,
            {"title": "Renamed", "base_branch": "develop"},
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["task"]["title"], "Renamed")
        self.assertEqual(response.json()["task"]["base_branch"], "develop")

    def test_patch_running_task_is_rejected(self):
        task = self.post(
            self.list_url,
            {"title": "Running", "agent_id": "workflow-developer"},
        ).json()["task"]
        WorkflowTask.objects.filter(pk=task["id"]).update(
            status=WorkflowTask.Status.RUNNING,
        )
        detail_url = reverse(
            "project-workflow-task-detail",
            args=(self.project.pk, task["id"]),
        )
        response = self.patch(detail_url, {"title": "Too late"})
        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
