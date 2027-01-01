"""Tests for employee API discovery and access filtering."""

from http import HTTPStatus

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from agents.models import AgentProfile


class EmployeeApiCapabilitiesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="api-employee")
        self.profile = AgentProfile.objects.create(
            slug="api-employee",
            name="API Employee",
            initials="AE",
            role="Developer",
            user=self.user,
            chat_api_token="employee-capabilities-token",
            api_access_enabled=True,
        )
        self.url = reverse("api-capabilities")
        self.headers = {"Authorization": "Token employee-capabilities-token"}

    def test_capabilities_requires_an_employee_token(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_session_authentication_does_not_bypass_employee_token_requirement(self):
        self.client.force_login(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_capabilities_lists_only_employee_api_operations(self):
        response = self.client.get(self.url, headers=self.headers)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(payload["employee"]["id"], self.profile.slug)
        self.assertEqual(payload["openapi_url"], "/api/schema/")
        self.assertEqual(payload["scopes"], ["discovery", "office_chat", "project_memory"])
        endpoints = {(endpoint["method"], endpoint["path"]) for endpoint in payload["endpoints"]}
        self.assertEqual(
            endpoints,
            {
                ("GET", "/api/v1/capabilities/"),
                ("POST", "/api/v1/chat/messages/"),
                ("PATCH", "/api/v1/chat/messages/{message_id}/"),
                ("DELETE", "/api/v1/chat/messages/{message_id}/"),
                ("GET", "/api/v1/projects/{project_id}/memory/"),
                ("POST", "/api/v1/projects/{project_id}/memory/"),
                ("GET", "/api/v1/projects/{project_id}/memory/search/"),
                ("GET", "/api/v1/projects/{project_id}/memory/{memory_id}/"),
                ("PATCH", "/api/v1/projects/{project_id}/memory/{memory_id}/"),
            },
        )
        self.assertNotIn("chat_api_token", response.content.decode())
        self.assertNotIn("employee-capabilities-token", response.content.decode())

    def test_director_discovers_memory_delete_operation(self):
        director = get_user_model().objects.create_superuser(
            username="api-director",
            email="api-director@example.com",
            password="test-pass-123",
        )
        self.profile.user = director
        self.profile.save(update_fields=["user"])

        response = self.client.get(self.url, headers=self.headers)

        self.assertEqual(response.status_code, HTTPStatus.OK)
        operations = {
            (endpoint["method"], endpoint["path"]) for endpoint in response.json()["endpoints"]
        }
        self.assertIn(
            ("DELETE", "/api/v1/projects/{project_id}/memory/{memory_id}/"),
            operations,
        )

    def test_disabled_employee_access_revokes_discovery(self):
        self.profile.api_access_enabled = False
        self.profile.save(update_fields=["api_access_enabled"])

        response = self.client.get(self.url, headers=self.headers)

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_inactive_employee_user_cannot_discover_api(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.get(self.url, headers=self.headers)

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
