"""Application configuration for account management."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Configure user access and audit logging."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
