"""Account, user administration, and audit API routes."""

from django.urls import path

from accounts.api import (
    audit_log_list,
    initial_admin_setup,
    session_status,
    sign_in,
    sign_out,
    user_detail,
    user_list_create,
)

urlpatterns = [
    path("auth/session/", session_status, name="auth-session"),
    path("auth/setup/", initial_admin_setup, name="auth-setup"),
    path("auth/login/", sign_in, name="auth-login"),
    path("auth/logout/", sign_out, name="auth-logout"),
    path("users/", user_list_create, name="user-list-create"),
    path("users/<int:user_id>/", user_detail, name="user-detail"),
    path("audit/", audit_log_list, name="audit-log-list"),
]
