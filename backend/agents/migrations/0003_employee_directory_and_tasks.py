"""Add employee duties, avatars, HR, and personal task tracking."""

import django.db.models.deletion

from django.db import migrations, models


DEFAULT_DUTIES = {
    "project-manager": (
        "Принимает задачи и уточняет требования; координирует этапы проекта; "
        "декомпозирует работу, назначает исполнителей и готовит итоговый отчёт."
    ),
    "architect": (
        "Анализирует требования; проектирует архитектуру и потоки данных; "
        "определяет технические решения, совместимость, риски и стратегию тестирования."
    ),
    "developer": (
        "Реализует согласованный план; изучает существующий код и инструкции проекта; "
        "добавляет тесты, запускает проверки и документирует изменения."
    ),
    "reviewer": (
        "Независимо проверяет изменения; ищет ошибки, уязвимости и граничные случаи; "
        "оценивает соответствие требованиям и формирует замечания."
    ),
    "tester": (
        "Проверяет критерии приёмки; выполняет автоматические и ручные проверки; "
        "фиксирует дефекты и подтверждает фактические результаты тестирования."
    ),
    "release": (
        "Собирает результаты разработки, ревью и QA; проверяет готовность материалов; "
        "формирует итоговый отчёт и рекомендации по выпуску."
    ),
}


def add_hr_and_default_duties(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    for slug, duties in DEFAULT_DUTIES.items():
        agent_model.objects.filter(slug=slug, duties="").update(duties=duties)

    agent_model.objects.get_or_create(
        slug="hr",
        defaults={
            "name": "HR",
            "initials": "HR",
            "role": "HR-менеджер",
            "duties": (
                "Ведёт каталог AI-сотрудников; поддерживает сведения о ролях и должностных "
                "обязанностях; помогает распределять задачи и следит за их актуальностью."
            ),
            "sort_order": 0,
            "is_active": True,
        },
    )


def remove_hr(apps, schema_editor):
    apps.get_model("agents", "AgentProfile").objects.filter(slug="hr").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0002_project_manager"),
    ]

    operations = [
        migrations.AddField(
            model_name="agentprofile",
            name="duties",
            field=models.TextField(blank=True, default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="avatar_url",
            field=models.URLField(blank=True, default="", max_length=500),
            preserve_default=False,
        ),
        migrations.CreateModel(
            name="AgentTask",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("title", models.CharField(max_length=160)),
                ("description", models.TextField(blank=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "В плане"),
                            ("in_progress", "Выполняется"),
                            ("completed", "Выполнена"),
                        ],
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "agent",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tasks",
                        to="agents.agentprofile",
                    ),
                ),
            ],
            options={
                "verbose_name": "Задача сотрудника",
                "verbose_name_plural": "Задачи сотрудников",
                "ordering": ("-created_at",),
            },
        ),
        migrations.RunPython(add_hr_and_default_duties, remove_hr),
    ]
