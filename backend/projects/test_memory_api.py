"""Tests for project memory API authorization, moderation, and search."""

from http import HTTPStatus

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from projects.models import Project, ProjectMemory


class ProjectMemoryApiTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(
            username="memory-admin",
            email="memory-admin@example.com",
            password="test-pass-123",
        )
        self.client.force_login(self.admin)
        self.project = Project.objects.create(name="Memory API project")
        self.list_url = reverse("project-memory-list", kwargs={"project_id": self.project.pk})

    @staticmethod
    def _create_agent_user(slug, role, *, position=None, token=""):
        user = get_user_model().objects.create_user(username=slug, password="test-pass-123")
        profile = AgentProfile.objects.create(
            slug=slug,
            name=slug.replace("-", " ").title(),
            initials="MM",
            role=role,
            position=position,
            user=user,
            chat_api_token=token,
            is_hired=True,
        )
        return user, profile

    def test_create_list_and_search_memory(self):
        response = self.client.post(
            self.list_url,
            data={
                "title": "Правило авторизации",
                "content": "API использует Django Session Authentication.",
                "kind": "convention",
                "tags": ["auth", "Django"],
                "status": "approved",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        memory = ProjectMemory.objects.get(pk=response.json()["memory"]["id"])
        self.assertEqual(memory.status, ProjectMemory.Status.APPROVED)
        self.assertEqual(memory.created_by_user, self.admin)
        self.assertEqual(self.client.get(self.list_url).json()["count"], 1)

        search = self.client.get(
            reverse("project-memory-search", kwargs={"project_id": self.project.pk}),
            {"q": "авториза"},
        )
        self.assertEqual(search.status_code, HTTPStatus.OK)
        self.assertEqual(search.json()["memories"][0]["id"], memory.pk)

    def test_contributor_creates_only_own_draft_and_cannot_approve_it(self):
        user, profile = self._create_agent_user("memory-author", "QA Engineer")
        self.project.team_members.add(profile)
        self.client.force_login(user)
        response = self.client.post(
            self.list_url,
            data={
                "title": "Проверка релизного процесса",
                "content": "После проверки QA нужно сохранить отчёт.",
                "kind": "experience",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        memory = ProjectMemory.objects.get(pk=response.json()["memory"]["id"])
        self.assertEqual(memory.status, ProjectMemory.Status.DRAFT)
        self.assertEqual(memory.created_by_agent, profile)

        approval = self.client.patch(
            reverse(
                "project-memory-detail",
                kwargs={"project_id": self.project.pk, "memory_id": memory.pk},
            ),
            data={"status": "approved"},
            content_type="application/json",
        )
        self.assertEqual(approval.status_code, HTTPStatus.FORBIDDEN)

    def test_contributor_sees_approved_and_own_drafts_only(self):
        user, profile = self._create_agent_user("memory-reader", "Developer")
        self.project.team_members.add(profile)
        self.client.force_login(user)
        own = ProjectMemory.objects.create(
            project=self.project,
            title="Свой черновик",
            content="Содержание",
            created_by_user=user,
            created_by_agent=profile,
        )
        ProjectMemory.objects.create(
            project=self.project,
            title="Чужой черновик",
            content="Содержание",
        )
        approved = ProjectMemory.objects.create(
            project=self.project,
            title="Общее знание",
            content="Утверждённое содержание",
            status=ProjectMemory.Status.APPROVED,
        )

        payload = self.client.get(self.list_url).json()
        self.assertEqual({item["id"] for item in payload["memories"]}, {own.pk, approved.pk})

    def test_contributor_can_edit_own_draft_but_not_another_employee_draft(self):
        user, profile = self._create_agent_user("memory-editor", "Developer")
        self.project.team_members.add(profile)
        self.client.force_login(user)
        own = ProjectMemory.objects.create(
            project=self.project,
            title="Старый заголовок",
            content="Текст",
            created_by_user=user,
            created_by_agent=profile,
        )
        other = ProjectMemory.objects.create(
            project=self.project,
            title="Чужая запись",
            content="Текст",
        )
        own_url = reverse(
            "project-memory-detail",
            kwargs={"project_id": self.project.pk, "memory_id": own.pk},
        )
        other_url = reverse(
            "project-memory-detail",
            kwargs={"project_id": self.project.pk, "memory_id": other.pk},
        )
        own_response = self.client.patch(
            own_url,
            data={"title": "Новый заголовок"},
            content_type="application/json",
        )
        other_response = self.client.patch(
            other_url,
            data={"title": "Подмена"},
            content_type="application/json",
        )
        self.assertEqual(own_response.status_code, HTTPStatus.OK)
        self.assertEqual(other_response.status_code, HTTPStatus.NOT_FOUND)

    def test_manager_can_approve_and_archive_but_cannot_delete(self):
        position = AgentPosition.objects.get(workflow_key="project-manager")
        user, manager = self._create_agent_user(
            "memory-manager", position.name, position=position
        )
        draft = ProjectMemory.objects.create(
            project=self.project,
            title="Решение",
            content="Проверенное решение",
        )
        self.client.force_login(user)
        detail_url = reverse(
            "project-memory-detail",
            kwargs={"project_id": self.project.pk, "memory_id": draft.pk},
        )

        approved = self.client.patch(
            detail_url,
            data={"status": "approved"},
            content_type="application/json",
        )
        self.assertEqual(approved.status_code, HTTPStatus.OK)
        draft.refresh_from_db()
        self.assertEqual(draft.status, ProjectMemory.Status.APPROVED)
        self.assertEqual(draft.approved_by_agent, manager)

        archived = self.client.patch(
            detail_url,
            data={"status": "archived"},
            content_type="application/json",
        )
        self.assertEqual(archived.status_code, HTTPStatus.OK)
        self.assertEqual(archived.json()["memory"]["status"], "archived")
        self.assertEqual(self.client.delete(detail_url).status_code, HTTPStatus.FORBIDDEN)

    def test_director_can_delete_memory(self):
        memory = ProjectMemory.objects.create(
            project=self.project,
            title="Удаляемая запись",
            content="Текст",
        )
        detail_url = reverse(
            "project-memory-detail",
            kwargs={"project_id": self.project.pk, "memory_id": memory.pk},
        )
        self.assertEqual(self.client.delete(detail_url).status_code, HTTPStatus.NO_CONTENT)
        self.assertFalse(ProjectMemory.objects.filter(pk=memory.pk).exists())

    def test_agent_token_can_create_a_draft(self):
        user, profile = self._create_agent_user(
            "memory-token-agent", "Developer", token="memory-token-123"
        )
        self.project.team_members.add(profile)
        self.client.logout()
        response = self.client.post(
            self.list_url,
            data={
                "title": "Технический факт",
                "content": "В проекте используется PostgreSQL.",
            },
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {profile.chat_api_token}",
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        memory = ProjectMemory.objects.get(pk=response.json()["memory"]["id"])
        self.assertEqual(memory.created_by_user, user)
        self.assertEqual(memory.created_by_agent, profile)

    def test_search_requires_query_and_limit_is_bounded(self):
        search_url = reverse(
            "project-memory-search", kwargs={"project_id": self.project.pk}
        )
        self.assertEqual(self.client.get(search_url).status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(
            self.client.get(self.list_url, {"limit": "201"}).status_code,
            HTTPStatus.BAD_REQUEST,
        )


    def test_non_member_cannot_read_project_memory(self):
        user, profile = self._create_agent_user("memory-outsider", "Developer")
        self.client.force_login(user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)


class ProjectMemoryApiAuthenticationTests(TestCase):
    def test_memory_api_requires_session_or_agent_token(self):
        project = Project.objects.create(name="Private memory")
        response = self.client.get(
            reverse("project-memory-list", kwargs={"project_id": project.pk})
        )
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
