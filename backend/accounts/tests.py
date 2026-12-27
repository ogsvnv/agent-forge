"""Tests for first-admin bootstrap, sessions, user management and audit logs."""

from http import HTTPStatus

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.models import AuditLog, BootstrapState

User = get_user_model()


class AuthenticationApiTests(TestCase):
    """Verify one-time bootstrap and regular session authentication."""

    def test_session_reports_initial_setup_when_database_has_no_users(self):
        response = self.client.get(reverse("auth-session"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertTrue(response.json()["setup_required"])
        self.assertFalse(response.json()["authenticated"])
        self.assertIn("csrftoken", response.cookies)

    def test_first_user_becomes_administrator_and_is_signed_in(self):
        response = self.client.post(
            reverse("auth-setup"),
            data={
                "username": "owner",
                "email": "owner@example.com",
                "password": "SafePass-2026!xy",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        user = User.objects.get(username="owner")
        self.assertTrue(user.is_superuser)
        self.assertTrue(user.is_staff)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertTrue(AuditLog.objects.filter(action="auth.bootstrap", actor=user).exists())
        self.assertTrue(
            BootstrapState.objects.filter(key=BootstrapState.INITIAL_ADMIN).exists()
        )

    def test_initial_setup_is_closed_after_first_user_exists(self):
        User.objects.create_user(username="existing", password="SafePass-2026!xy")

        response = self.client.post(
            reverse("auth-setup"),
            data={"username": "intruder", "password": "SafePass-2026!xy"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertFalse(User.objects.filter(username="intruder").exists())

    def test_login_and_logout_are_recorded(self):
        user = User.objects.create_user(username="member", password="SafePass-2026!xy")

        login_response = self.client.post(
            reverse("auth-login"),
            data={"username": "member", "password": "SafePass-2026!xy"},
            content_type="application/json",
        )
        logout_response = self.client.post(reverse("auth-logout"))

        self.assertEqual(login_response.status_code, HTTPStatus.OK)
        self.assertEqual(logout_response.status_code, HTTPStatus.OK)
        self.assertTrue(AuditLog.objects.filter(action="auth.login", actor=user).exists())
        self.assertTrue(AuditLog.objects.filter(action="auth.logout", actor=user).exists())

    def test_wrong_password_does_not_create_session(self):
        User.objects.create_user(username="member", password="SafePass-2026!xy")

        response = self.client.post(
            reverse("auth-login"),
            data={"username": "member", "password": "incorrect"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)
        self.assertNotIn("_auth_user_id", self.client.session)


class UserManagementApiTests(TestCase):
    """Verify administrator-only user management and safe role changes."""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin", email="admin@example.com", password="SafePass-2026!xy"
        )
        self.client.force_login(self.admin)

    def test_admin_can_create_regular_user_by_default(self):
        response = self.client.post(
            reverse("user-list-create"),
            data={
                "username": "developer",
                "email": "developer@example.com",
                "password": "OtherSafe-2026!xy",
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        user = User.objects.get(username="developer")
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_staff)
        self.assertTrue(
            AuditLog.objects.filter(actor=self.admin, action="http.mutation").exists()
        )

    def test_regular_user_cannot_list_accounts(self):
        regular_user = User.objects.create_user(username="member", password="SafePass-2026!xy")
        self.client.force_login(regular_user)

        response = self.client.get(reverse("user-list-create"))

        self.assertEqual(response.status_code, HTTPStatus.FORBIDDEN)

    def test_last_active_admin_cannot_be_demoted(self):
        response = self.client.patch(
            reverse("user-detail", kwargs={"user_id": self.admin.pk}),
            data={"is_admin": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)

    def test_last_active_admin_cannot_be_deactivated(self):
        response = self.client.patch(
            reverse("user-detail", kwargs={"user_id": self.admin.pk}),
            data={"is_active": False},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_can_view_audit_log(self):
        AuditLog.objects.create(
            actor=self.admin,
            action="test.event",
            target_type="test",
            message="Проверка журнала.",
        )

        response = self.client.get(reverse("audit-log-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertEqual(response.json()["entries"][0]["action"], "test.event")
