# ruff: noqa: I001
"""Persistent projects and their eight management stages."""

import uuid

from agents.models import AgentPosition, AgentProfile
from django.db import models, transaction
from django.db.models import Q


DEFAULT_PROJECT_STAGES = (
    (
        1,
        "Приём и уточнение задачи",
        "Project Manager фиксирует цель, ожидаемый результат и ограничения проекта.",
    ),
    (
        2,
        "Анализ требований и архитектуры",
        "Architect изучает репозиторий, документацию и предлагает техническое решение.",
    ),
    (
        3,
        "Согласование плана",
        "Project Manager представляет план пользователю и фиксирует согласованные условия.",
    ),
    (
        4,
        "Декомпозиция и планирование",
        "Работа разбивается на проверяемые задачи с критериями готовности и зависимостями.",
    ),
    (
        5,
        "Назначение исполнителей",
        "Project Manager распределяет задачи между сотрудниками и определяет порядок выполнения.",
    ),
    (
        6,
        "Разработка и контроль выполнения",
        "Developer выполняет задачи; Project Manager следит за прогрессом, сроками и блокерами.",
    ),
    (
        7,
        "Проверка и устранение замечаний",
        (
            "Reviewer проверяет изменения, QA Engineer запускает тесты, "
            "Developer исправляет замечания."
        ),
    ),
    (
        8,
        "Итоговый отчёт и подготовка релиза",
        "Release Manager собирает результаты, отчёты проверок и готовит pull request.",
    ),
)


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

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        is_new = self._state.adding
        with transaction.atomic():
            super().save(*args, **kwargs)
            if is_new:
                ProjectStage.objects.bulk_create(
                    [
                        ProjectStage(
                            project=self,
                            number=number,
                            title=title,
                            description=description,
                        )
                        for number, title, description in DEFAULT_PROJECT_STAGES
                    ]
                )


class ProjectStage(models.Model):
    """One persisted stage in the standard eight-step project lifecycle."""

    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает"
        IN_PROGRESS = "in_progress", "В работе"
        COMPLETED = "completed", "Завершён"
        BLOCKED = "blocked", "Заблокирован"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="stages")
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    responsible_agent = models.ForeignKey(
        AgentProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_stages",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    last_message = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("number",)
        constraints = [
            models.UniqueConstraint(
                fields=("project", "number"),
                name="uniq_project_stage_number",
            ),
            models.CheckConstraint(
                condition=Q(number__gte=1, number__lte=8),
                name="project_stage_number_range",
            ),
        ]
        verbose_name = "Этап проекта"
        verbose_name_plural = "Этапы проекта"

    def __str__(self) -> str:
        return f"{self.project}: {self.number}. {self.title}"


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
    workflow_step = models.OneToOneField(
        "workflows.WorkflowStep",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="project_task",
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
