"""Persistent bootstrap state and user activity audit records."""

from django.conf import settings
from django.db import models


class BootstrapState(models.Model):
    """Database lock used to make initial administrator creation one-time."""

    INITIAL_ADMIN = "initial-admin"

    key = models.CharField(max_length=32, primary_key=True)

    class Meta:
        verbose_name = "Состояние первичной настройки"
        verbose_name_plural = "Состояние первичной настройки"


class AuditLog(models.Model):
    """Immutable record of a security or user-initiated change."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
        verbose_name="Пользователь",
    )
    action = models.CharField(max_length=64, verbose_name="Действие")
    target_type = models.CharField(max_length=100, blank=True, verbose_name="Тип объекта")
    target_id = models.CharField(max_length=100, blank=True, verbose_name="Объект")
    message = models.CharField(max_length=255, blank=True, verbose_name="Описание")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP-адрес")
    user_agent = models.CharField(max_length=512, blank=True, verbose_name="Браузер")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата и время")

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Запись журнала"
        verbose_name_plural = "Журнал действий"
        indexes = [
            models.Index(fields=("-created_at",), name="accounts_audit_created_idx"),
            models.Index(fields=("action", "-created_at"), name="accounts_audit_action_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} — {self.action}"
