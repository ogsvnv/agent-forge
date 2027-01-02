# ruff: noqa: I001
"""Persistent projects and tasks."""

import uuid

from agents.models import AgentPosition, AgentProfile
from django.conf import settings
from django.db import models


class Project(models.Model):
    """A managed project with an optional GitHub repository and reusable context."""

    class Type(models.TextChoices):
        GITHUB = "github", "GitHub"
        UNIVERSAL = "universal", "Универсальный"

    class Status(models.TextChoices):
        PLANNED = "planned", "Запланирован"
        ACTIVE = "active", "В работе"
        ON_HOLD = "on_hold", "Приостановлен"
        COMPLETED = "completed", "Завершён"
        CANCELLED = "cancelled", "Отменён"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    project_type = models.CharField(max_length=16, choices=Type.choices, default=Type.GITHUB)
    description = models.TextField(blank=True)
    direction = models.CharField(max_length=120, blank=True)
    goal = models.TextField(blank=True)
    expected_result = models.TextField(blank=True)
    success_criteria = models.TextField(blank=True)
    initial_context = models.TextField(blank=True)
    constraints = models.TextField(blank=True)
    reference_materials = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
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
    # Deferred execution: the linked workflow step is dispatched only at or
    # after this time. Null means the task runs as soon as it is ready.
    scheduled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"

    def __str__(self) -> str:
        return self.title


class ProjectMemory(models.Model):
    """Reusable knowledge owned by a project rather than an individual DSH session."""

    class Kind(models.TextChoices):
        ARCHITECTURE = "architecture", "Архитектура"
        DECISION = "decision", "Архитектурное решение"
        CONVENTION = "convention", "Правило разработки"
        ISSUE = "issue", "Известная проблема"
        EXPERIENCE = "experience", "Опыт выполнения"

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        APPROVED = "approved", "Утверждено"
        ARCHIVED = "archived", "Архив"

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="memories",
        verbose_name="Проект",
    )
    title = models.CharField(max_length=180, verbose_name="Заголовок")
    content = models.TextField(verbose_name="Содержание")
    kind = models.CharField(
        max_length=24,
        choices=Kind.choices,
        default=Kind.EXPERIENCE,
        verbose_name="Тип знания",
    )
    tags = models.JSONField(default=list, blank=True, verbose_name="Теги")
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT,
        verbose_name="Статус",
    )
    created_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_created",
        verbose_name="Автор (пользователь)",
    )
    created_by_agent = models.ForeignKey(
        AgentProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_created",
        verbose_name="Автор (сотрудник)",
    )
    updated_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_updated",
        verbose_name="Изменил (пользователь)",
    )
    updated_by_agent = models.ForeignKey(
        AgentProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_updated",
        verbose_name="Изменил (сотрудник)",
    )
    approved_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_approved",
        verbose_name="Утвердил (пользователь)",
    )
    approved_by_agent = models.ForeignKey(
        AgentProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_memories_approved",
        verbose_name="Утвердил (сотрудник)",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at", "-created_at")
        indexes = [
            models.Index(
                fields=("project", "status", "-updated_at"),
                name="proj_memory_proj_stat_upd_idx",
            ),
        ]
        verbose_name = "Запись памяти проекта"
        verbose_name_plural = "Память проектов"

    def __str__(self) -> str:
        return f"{self.project.name}: {self.title}"
