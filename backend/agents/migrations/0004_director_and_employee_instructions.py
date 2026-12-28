"""Add Director, employee avatars, and Markdown instructions."""

from django.db import migrations, models  # noqa: I001


DEFAULT_INSTRUCTIONS = {
    "director": (
        "# Директор\n\n"
        "Руководи работой AI-компании. Формулируй цели, принимай решения о найме, "
        "распределении ответственности и приоритетах. Следи, чтобы сотрудники работали "
        "по своим инструкциям и передавали проверяемые результаты."
    ),
    "project-manager": (
        "# Project Manager\n\n"
        "Принимай задачи, уточняй требования, координируй этапы проекта и декомпозируй работу. "
        "Назначай ответственных, контролируй сроки и готовь итоговый отчёт."
    ),
    "architect": (
        "# Architect\n\n"
        "Анализируй требования, проектируй архитектуру и потоки данных. Определяй технические "
        "решения, совместимость, риски и стратегию тестирования."
    ),
    "developer": (
        "# Developer\n\n"
        "Изучай AGENTS.md и существующий стиль проекта. Реализуй согласованный план, добавляй "
        "тесты, запускай проверки, документируй изменения и не меняй основную ветку."
    ),
    "reviewer": (
        "# Reviewer\n\n"
        "Независимо проверяй изменения, ищи ошибки, уязвимости и граничные случаи. "
        "Оценивай соответствие требованиям и формируй конкретные замечания."
    ),
    "tester": (
        "# QA Engineer\n\n"
        "Проверяй критерии приёмки, выполняй автоматические и ручные проверки. "
        "Фиксируй дефекты и подтверждай фактические результаты тестирования."
    ),
    "release": (
        "# Release Manager\n\n"
        "Собирай результаты разработки, ревью и QA. Проверяй готовность материалов, "
        "формируй итоговый отчёт и рекомендации по выпуску."
    ),
}


def promote_hr_to_director(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    task_model = apps.get_model("agents", "AgentTask")
    hr = agent_model.objects.filter(slug="hr").first()
    director = agent_model.objects.filter(slug="director").first()

    if hr and director:
        task_model.objects.filter(agent=hr).update(agent=director)
        hr.delete()
    elif hr:
        hr.slug = "director"
        hr.name = "Директор"
        hr.initials = "ДИ"
        hr.role = "Директор компании"
        hr.duties = (
            "Руководит компанией, определяет приоритеты, нанимает сотрудников и "
            "контролирует результаты их работы."
        )
        hr.sort_order = 0
        hr.save(
            update_fields=("slug", "name", "initials", "role", "duties", "sort_order")
        )
    else:
        agent_model.objects.get_or_create(
            slug="director",
            defaults={
                "name": "Директор",
                "initials": "ДИ",
                "role": "Директор компании",
                "duties": (
                    "Руководит компанией, определяет приоритеты, нанимает сотрудников и "
                    "контролирует результаты их работы."
                ),
                "sort_order": 0,
                "is_active": True,
            },
        )

    for slug, instructions in DEFAULT_INSTRUCTIONS.items():
        agent_model.objects.filter(slug=slug, instructions="").update(
            instructions=instructions
        )


def restore_hr(apps, schema_editor):
    agent_model = apps.get_model("agents", "AgentProfile")
    director = agent_model.objects.filter(slug="director").first()
    if director:
        director.slug = "hr"
        director.name = "HR"
        director.initials = "HR"
        director.role = "HR-менеджер"
        director.save(update_fields=("slug", "name", "initials", "role"))


class Migration(migrations.Migration):
    dependencies = [
        ("agents", "0003_employee_directory_and_tasks"),
    ]

    operations = [
        migrations.AddField(
            model_name="agentprofile",
            name="instructions",
            field=models.TextField(blank=True, default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="avatar",
            field=models.FileField(blank=True, default="", upload_to="employee-avatars/"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="agentprofile",
            name="is_hired",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(promote_hr_to_director, restore_hr),
    ]
