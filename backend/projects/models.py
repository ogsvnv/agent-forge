# ruff: noqa: I001
"""Persistent projects and tasks."""

import uuid

from agents.models import AgentPosition, AgentProfile
from django.db import models


class Project(models.Model):
    """A repository-backed or planned software project managed by the team."""

    class Status(models.TextChoices):
        PLANNED = "planned", "Запланирован"
        ACTIVE = "active", "В работе"
        ON_HOLD = "on_hold", "Приостановлен"
        COMPLETED = "completed", "Завершён"
        CANCELLED = "cancelled", "Отменён"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    repository_url = models.CharField(max_length=500, blank=True)
    default_branch = models.CharField(max_length=255, default="main")
    # Per-project GitHub credentials. Stored write-only: the public API never
    # serializes them, only the private worker API hands them to the dsh-worker.
    github_ssh_private_key = models.TextField(blank=True)
    github_token = models.CharField(max_length=255, blank=True)
    team_members = models.ManyToManyField(
        "agents.AgentProfile",
        blank=True,
        related_name="projects",
        verbose_name="Сотрудники проекта",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at", "-created_at")
        verbose_name = "Проект"
        verbose_name_plural = "Проекты"

    @property
    def has_github_credentials(self) -> bool:
        """Whether any GitHub credential is stored for this project."""
        return bool(self.github_ssh_private_key.strip() or self.github_token.strip())

    def __str__(self) -> str:
        return self.name


class ProjectTask(models.Model):
    """A company-wide task assigned to an employee in a specific position."""

    class Status(models.TextChoices):
        PENDING = "pending", "В плане"
        IN_PROGRESS = "in_progress", "В работе"
        COMPLETED = "completed", "Выполнена"
        BLOCKED = "blocked", "Заблокирована"

    project = models.ForeignKey(
        Project,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
    )
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    position = models.ForeignKey(
        AgentPosition,
        on_delete=models.PROTECT,
        related_name="project_tasks",
    )
    executor = models.ForeignKey(
        AgentProfile,
        on_delete=models.PROTECT,
        related_name="assigned_project_tasks",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"

    def __str__(self) -> str:
        return self.title
