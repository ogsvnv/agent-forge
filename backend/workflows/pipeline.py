"""Declarative project workflow owned by the Django orchestrator."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PipelineStep:
    """One employee assignment in the project delivery pipeline."""

    sequence: int
    key: str
    agent_slug: str
    title: str
    stage_numbers: tuple[int, ...]
    completed_stage_numbers: tuple[int, ...]
    objective: str
    output_contract: str = ""


PROJECT_PIPELINE = (
    PipelineStep(
        sequence=10,
        key="intake",
        agent_slug="project-manager",
        title="Приём и уточнение задачи",
        stage_numbers=(1,),
        completed_stage_numbers=(1,),
        objective=(
            "Изучи описание проекта и репозиторий. Зафиксируй цель, пользователей, сценарии, "
            "ограничения, критерии приёмки и разумные допущения. Если сведений недостаточно, "
            "перечисли вопросы, но подготовь рабочую постановку на основе обозначенных допущений. "
            "Если репозиторий создан автоматически для этой задачи, изучи созданный GitHub "
            "README.md и замени шаблонное содержимое на паспорт проекта: назначение, цели, "
            "основные возможности, требования, критерии приёмки, ограничения и инструкции "
            "для разработки. Не удаляй полезную информацию, если README уже содержательный."
        ),
    ),
    PipelineStep(
        sequence=20,
        key="architecture",
        agent_slug="architect",
        title="Анализ требований и архитектуры",
        stage_numbers=(2,),
        completed_stage_numbers=(2,),
        objective=(
            "Используя постановку Project Manager, изучи репозиторий и подготовь техническое "
            "решение: компоненты, потоки данных, затрагиваемые файлы, совместимость, риски и "
            "стратегию тестирования. Не изменяй код."
        ),
    ),
    PipelineStep(
        sequence=30,
        key="planning",
        agent_slug="project-manager",
        title="Согласование и декомпозиция плана",
        stage_numbers=(3, 4, 5),
        completed_stage_numbers=(3, 4, 5),
        objective=(
            "Объедини постановку и архитектурное решение в исполнимый план. "
            "Разбей работу на последовательные задачи, задай критерии готовности, "
            "зависимости и назначение Developer. "
            "Не изменяй код."
        ),
    ),
    PipelineStep(
        sequence=40,
        key="implementation",
        agent_slug="developer",
        title="Разработка и контроль выполнения",
        stage_numbers=(6,),
        completed_stage_numbers=(6,),
        objective=(
            "Реализуй согласованный план. Сначала изучи AGENTS.md и существующий стиль. Внеси "
            "минимальные совместимые изменения, добавь релевантные тесты и запусти проверки. "
            "Не меняй основную ветку и не сливай изменения."
        ),
    ),
    PipelineStep(
        sequence=50,
        key="review",
        agent_slug="reviewer",
        title="Проверка изменений",
        stage_numbers=(7,),
        completed_stage_numbers=(),
        objective=(
            "Проведи независимое ревью изменений последнего commit (git show HEAD) "
            "относительно постановки и плана. Проверь корректность, безопасность, граничные "
            "случаи и тесты. Не изменяй файлы. Верни замечания с путями и строками."
        ),
        output_contract=(
            "Первая строка результата должна быть строго REVIEW_RESULT: APPROVED или "
            "REVIEW_RESULT: CHANGES_REQUIRED. APPROVED допустим только без блокирующих замечаний."
        ),
    ),
    PipelineStep(
        sequence=60,
        key="testing",
        agent_slug="tester",
        title="Тестирование и проверка качества",
        stage_numbers=(7,),
        completed_stage_numbers=(7,),
        objective=(
            "Проведи QA по критериям приёмки и результатам ревью. Изучи инструкции репозитория, "
            "выбери и запусти подходящие автоматические проверки. Не исправляй код. Укажи "
            "команды и фактические результаты."
        ),
        output_contract=(
            "Первая строка результата должна быть строго "
            "TEST_RESULT: PASSED или TEST_RESULT: FAILED. "
            "PASSED допустим только если необходимые проверки "
            "действительно выполнены успешно."
        ),
    ),
    PipelineStep(
        sequence=70,
        key="release",
        agent_slug="release",
        title="Итоговый отчёт и подготовка релиза",
        stage_numbers=(8,),
        completed_stage_numbers=(8,),
        objective=(
            "Подготовь итоговый отчёт: что сделано, результаты ревью и тестирования, ветка и "
            "последний commit SHA, ограничения и следующий шаг. Не создавай Pull Request, не "
            "выполняй merge и не публикуй в production."
        ),
    ),
)

PROJECT_PIPELINE_BY_KEY = {step.key: step for step in PROJECT_PIPELINE}
PROJECT_PIPELINE_KEYS = frozenset(PROJECT_PIPELINE_BY_KEY)
