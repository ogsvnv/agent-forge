"""Persistent AI employee profiles and their manually managed tasks."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower


class AgentPosition(models.Model):
    """A reusable position in the company and, optionally, a workflow role."""

    name = models.CharField(max_length=100)
    workflow_key = models.CharField(max_length=40, blank=True, null=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(Lower("name"), name="uniq_agent_position_name_ci"),
        ]
        verbose_name = "Должность"
        verbose_name_plural = "Должности"

    def __str__(self) -> str:
        return self.name


class AgentProfile(models.Model):
    """An AI employee and their fixed place in the office."""

    slug = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    initials = models.CharField(max_length=4)
    role = models.CharField(max_length=100)
    position = models.ForeignKey(
        AgentPosition,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="employees",
    )
    duties = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    avatar = models.FileField(upload_to="employee-avatars/", blank=True)
    avatar_url = models.URLField(max_length=500, blank=True)
    is_hired = models.BooleanField(default=False)
    is_on_vacation = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    director_enabled = models.BooleanField(default=True)
    director_interval_minutes = models.PositiveSmallIntegerField(
        default=15,
        validators=(MinValueValidator(1), MaxValueValidator(1440)),
    )
    director_last_run_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("sort_order", "name")
        verbose_name = "AI-сотрудник"
        verbose_name_plural = "AI-сотрудники"

    def __str__(self) -> str:
        return f"{self.name} — {self.role}"


class AgentTask(models.Model):
    """A task tracked on an individual employee's profile."""

    class Status(models.TextChoices):
        PENDING = "pending", "В плане"
        IN_PROGRESS = "in_progress", "Выполняется"
        COMPLETED = "completed", "Выполнена"

    agent = models.ForeignKey(AgentProfile, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Задача сотрудника"
        verbose_name_plural = "Задачи сотрудников"

    def __str__(self) -> str:
        return f"{self.agent.name}: {self.title}"
