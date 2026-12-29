"""Persistent workflow runs, steps, and their event history."""

import uuid

from agents.models import AgentProfile
from django.conf import settings
from django.db import models
from django.db.models import Q


class WorkflowRun(models.Model):
    """One durable execution of a development workflow."""

    class Status(models.TextChoices):
        QUEUED = "queued", "В очереди"
        RUNNING = "running", "Выполняется"
        WAITING = "waiting", "Ожидает"
        SUCCEEDED = "succeeded", "Завершён"
        FAILED = "failed", "Ошибка"
        CANCELLED = "cancelled", "Отменён"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.OneToOneField(
        "projects.Project",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="workflow_run",
    )
    title = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Запуск workflow"
        verbose_name_plural = "Запуски workflow"

    def __str__(self) -> str:
        return self.title


class WorkflowDispatchLock(models.Model):
    """Singleton row used to serialize global DSH slot reservations."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)

    class Meta:
        verbose_name = "Блокировка диспетчера DSH"
        verbose_name_plural = "Блокировки диспетчера DSH"


class WorkflowStep(models.Model):
    """A role-specific step assigned to one AI employee."""

    class Status(models.TextChoices):
        QUEUED = "queued", "В очереди"
        RUNNING = "running", "Выполняется"
        REVIEW = "review", "На ревью"
        WAITING = "waiting", "Ожидает подтверждения"
        SUCCEEDED = "succeeded", "Завершён"
        FAILED = "failed", "Ошибка"
        CANCELLED = "cancelled", "Отменён"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(WorkflowRun, on_delete=models.CASCADE, related_name="steps")
    task = models.OneToOneField(
        "projects.ProjectTask",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="workflow_step",
    )
    agent = models.ForeignKey(AgentProfile, on_delete=models.PROTECT, related_name="steps")
    key = models.SlugField(max_length=40)
    title = models.CharField(max_length=200)
    last_message = models.TextField(blank=True)
    prompt = models.TextField(blank=True)
    base_branch = models.CharField(max_length=255, default="main")
    result = models.TextField(blank=True)
    sequence = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    celery_task_id = models.CharField(max_length=255, blank=True)
    worker_id = models.CharField(max_length=120, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    dsh_session_id = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    workspace_cleaned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("sequence", "created_at")
        constraints = [
            models.UniqueConstraint(fields=("run", "key"), name="uniq_workflow_step_key"),
            models.UniqueConstraint(
                fields=("agent",),
                condition=Q(status__in=("queued", "running", "review", "waiting")),
                name="uniq_active_step_per_agent",
            ),
        ]
        verbose_name = "Этап workflow"
        verbose_name_plural = "Этапы workflow"

    def __str__(self) -> str:
        return f"{self.run}: {self.title}"


class WorkflowTask(models.Model):
    """An executable unit of work assigned to one AI employee.

    Replaces the fixed stage pipeline: tasks are created freely, declare
    dependencies on other tasks, and are dispatched when all dependencies
    have succeeded. Execution state mirrors :class:`WorkflowStep`.
    """

    class Status(models.TextChoices):
        QUEUED = "queued", "В очереди"
        RUNNING = "running", "Выполняется"
        REVIEW = "review", "На ревью"
        WAITING = "waiting", "Ожидает подтверждения"
        SUCCEEDED = "succeeded", "Завершён"
        FAILED = "failed", "Ошибка"
        CANCELLED = "cancelled", "Отменён"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(
        WorkflowRun,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    project = models.ForeignKey(
        "projects.Project",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="workflow_tasks",
    )
    agent = models.ForeignKey(
        AgentProfile,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="workflow_tasks",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    dependencies = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="dependents",
        blank=True,
    )
    last_message = models.TextField(blank=True)
    prompt = models.TextField(blank=True)
    base_branch = models.CharField(max_length=255, default="main")
    result = models.TextField(blank=True)
    sequence = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    celery_task_id = models.CharField(max_length=255, blank=True)
    worker_id = models.CharField(max_length=120, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    dsh_session_id = models.CharField(max_length=255, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    workspace_cleaned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("sequence", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=("agent",),
                condition=Q(status__in=("queued", "running", "review", "waiting")),
                name="uniq_active_task_per_agent",
            ),
        ]
        verbose_name = "Задача workflow"
        verbose_name_plural = "Задачи workflow"

    def __str__(self) -> str:
        return f"{self.project or self.run}: {self.title}"


class WorkflowEvent(models.Model):
    """Append-only event received from Celery, DSH, or the system."""

    class Source(models.TextChoices):
        CELERY = "celery", "Celery"
        DSH = "dsh", "DSH"
        SYSTEM = "system", "Система"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    step = models.ForeignKey(
        WorkflowStep,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="events",
    )
    task = models.ForeignKey(
        WorkflowTask,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="events",
    )
    source = models.CharField(max_length=12, choices=Source.choices)
    event_type = models.CharField(max_length=80)
    message = models.TextField(blank=True)
    payload = models.JSONField(default=dict, blank=True)
    external_id = models.CharField(max_length=255, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("source", "external_id"),
                condition=Q(external_id__isnull=False),
                name="uniq_workflow_event_external_id",
            ),
        ]
        verbose_name = "Событие workflow"
        verbose_name_plural = "События workflow"

    def __str__(self) -> str:
        return f"{self.source}: {self.event_type}"


class ChatMessage(models.Model):
    """A user-authored message in the office chat (separate from workflow events)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
        verbose_name="Автор",
    )
    text = models.TextField(verbose_name="Текст")
    is_edited = models.BooleanField(default=False, verbose_name="Редактировалось")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Дата изменения")

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Сообщение чата"
        verbose_name_plural = "Сообщения чата"

    def __str__(self) -> str:
        return f"{self.author}: {self.text[:40]}"


class DshPromptLog(models.Model):
    """Immutable record of the exact text submitted to a DSH session."""

    class PromptType(models.TextChoices):
        TASK = "task", "Основное задание"
        RESUME = "resume", "Продолжение сессии"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    step = models.ForeignKey(WorkflowStep, on_delete=models.CASCADE, related_name="dsh_prompts")
    session_id = models.CharField(max_length=255)
    attempt_id = models.CharField(max_length=64)
    worker_id = models.CharField(max_length=120)
    prompt_type = models.CharField(max_length=12, choices=PromptType.choices)
    prompt = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("step", "attempt_id"),
                name="uniq_dsh_prompt_step_attempt",
            ),
        ]
        indexes = [
            models.Index(
                fields=("step", "-created_at"),
                name="dsh_prompt_step_created_idx",
            ),
        ]
        verbose_name = "Промпт DSH"
        verbose_name_plural = "Журнал промптов DSH"

    def __str__(self) -> str:
        return f"{self.step}: {self.get_prompt_type_display()} ({self.created_at:%Y-%m-%d %H:%M})"
