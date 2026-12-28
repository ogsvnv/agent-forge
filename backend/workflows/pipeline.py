"""Declarative employee assignments for the project workflow."""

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


PROJECT_PIPELINE = (
    PipelineStep(
        sequence=10,
        key="intake",
        agent_slug="project-manager",
        title="Приём и уточнение задачи",
        stage_numbers=(1,),
        completed_stage_numbers=(1,),
        objective=(
            "Изучи описание проекта, уточни цель, пользователей, сценарии, ограничения и "
            "критерии приёмки. Если GitHub Repository не указан, самостоятельно создай приватный "
            "репозиторий средствами DSH, подготовь README как паспорт проекта и отправь изменения "
            "в GitHub. Не проси Agent Forge или DSH Worker выполнять GitHub/Git-операции."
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
            "Используя постановку Project Manager, изучи проект и подготовь техническое "
            "решение: компоненты, потоки данных, затрагиваемые файлы, совместимость, риски и "
            "стратегию тестирования. Передай выводы Project Manager."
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
            "зависимости и назначение Developer."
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
            "Реализуй согласованный Project Manager план. Изучи AGENTS.md и существующий стиль, "
            "внеси изменения, добавь тесты, запусти проверки, создай commit и отправь рабочую "
            "ветку в GitHub. Не изменяй основную ветку."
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
            "Проведи независимое ревью изменений последнего commit относительно постановки "
            "и плана. Проверь корректность, безопасность, граничные случаи и тесты. "
            "Не изменяй файлы. Верни замечания Project Manager."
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
    ),
    PipelineStep(
        sequence=70,
        key="release",
        agent_slug="release",
        title="Итоговый отчёт и подготовка релиза",
        stage_numbers=(8,),
        completed_stage_numbers=(8,),
        objective=(
            "Подготовь итоговый отчёт: что сделано, результаты ревью и тестирования, рабочая "
            "ветка и последний commit SHA, ограничения и следующий шаг. Не изменяй основную "
            "ветку и не публикуй в production."
        ),
    ),
)

PROJECT_PIPELINE_BY_KEY = {step.key: step for step in PROJECT_PIPELINE}
PROJECT_PIPELINE_KEYS = frozenset(PROJECT_PIPELINE_BY_KEY)
