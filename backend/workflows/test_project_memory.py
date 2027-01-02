"""Tests for project memory context passed to DSH prompts."""

from types import SimpleNamespace

from agents.models import AgentPosition, AgentProfile
from django.test import TestCase, override_settings
from projects.models import Project, ProjectMemory, ProjectTask

from workflows.models import WorkflowRun
from workflows.orchestration import (
    _build_prompt,
    _build_task_prompt,
    _build_workflow_task_prompt,
    create_workflow_task,
)


class ProjectMemoryPromptTests(TestCase):
    def setUp(self):
        self.position = AgentPosition.objects.create(name="Memory Developer")
        self.agent = AgentProfile.objects.create(
            slug="memory-prompt-developer",
            name="Memory Developer",
            initials="MD",
            role="Developer",
            position=self.position,
            is_hired=True,
        )
        self.project = Project.objects.create(
            name="Prompt memory project",
            description="Project with durable knowledge.",
        )

    def _add_memory(self, title, content, status=ProjectMemory.Status.APPROVED):
        return ProjectMemory.objects.create(
            project=self.project,
            title=title,
            content=content,
            status=status,
        )

    def test_task_prompt_receives_approved_memory_not_drafts(self):
        self._add_memory(
            "Правило авторизации API",
            "Для API использовать Django Session Authentication.",
        )
        self._add_memory(
            "Черновик авторизации",
            "Не передавать этот черновик.",
            status=ProjectMemory.Status.DRAFT,
        )
        task = ProjectTask.objects.create(
            project=self.project,
            title="Проверить авторизацию API",
            description="Добавить тесты авторизации.",
            position=self.position,
            executor=self.agent,
        )
        prompt = _build_task_prompt(task, "memory-step", "main")
        self.assertIn("Правило авторизации API", prompt)
        self.assertNotIn("Черновик авторизации", prompt)

    def test_prompts_include_universal_project_brief(self):
        self.project.project_type = Project.Type.UNIVERSAL
        self.project.direction = "Исследования"
        self.project.goal = "Сравнить три рыночных сценария."
        self.project.expected_result = "Обоснованная рекомендация."
        self.project.constraints = "Не использовать неподтверждённые данные."
        self.project.save()

        workflow_task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Подготовить анализ",
        )
        workflow_task_prompt = _build_workflow_task_prompt(workflow_task)

        project_task = ProjectTask.objects.create(
            project=self.project,
            title="Проверить расчёты",
            position=self.position,
            executor=self.agent,
        )
        task_prompt = _build_task_prompt(project_task, "universal-task", "main")

        run = WorkflowRun.objects.get(project=self.project)
        spec = SimpleNamespace(
            agent_slug="project-manager",
            title="Сформировать план",
            objective="Подготовить план исследования.",
            key="intake",
        )
        pipeline_prompt = _build_prompt(run, spec, [], "main", "universal-pipeline", self.agent)

        for prompt in (workflow_task_prompt, task_prompt, pipeline_prompt):
            self.assertIn("ПРОЗРАЧНОСТЬ РАБОТЫ", prompt)
            self.assertIn("какой подход выбран и почему", prompt)
            self.assertIn("Сравнить три рыночных сценария.", prompt)
            self.assertIn("Обоснованная рекомендация.", prompt)
            self.assertIn("Не использовать неподтверждённые данные.", prompt)

    def test_workflow_task_prompt_receives_approved_memory(self):
        self._add_memory("Архитектура", "Состояние workflow хранится в PostgreSQL.")
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Проверить workflow",
            description="Проверить хранение workflow в PostgreSQL.",
        )
        prompt = _build_workflow_task_prompt(task)
        self.assertIn("Архитектура", prompt)
        self.assertIn("Состояние workflow хранится в PostgreSQL.", prompt)

    def test_pipeline_prompt_receives_project_memory(self):
        self._add_memory("Архитектура", "Состояние workflow хранится в PostgreSQL.")
        run = WorkflowRun.objects.get(project=self.project)
        spec = SimpleNamespace(
            agent_slug="architect",
            title="Спроектировать workflow",
            objective="Проверить хранение состояния workflow.",
            key="design",
        )
        prompt = _build_prompt(run, spec, [], "main", "memory-step", self.agent)
        self.assertIn("Архитектура", prompt)

    @override_settings(AGENT_CHAT_API_BASE_URL="http://agent-forge.local")
    def test_prompt_includes_memory_write_api_when_token_is_issued(self):
        self.agent.chat_api_token = "memory-agent-token"
        self.agent.api_access_enabled = True
        self.agent.save(update_fields=("chat_api_token", "api_access_enabled"))
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Сохранить опыт",
        )
        prompt = _build_workflow_task_prompt(task)
        self.assertIn(
            f"http://agent-forge.local/api/v1/projects/{self.project.pk}/memory/",
            prompt,
        )
        self.assertIn("Authorization: Token memory-agent-token", prompt)
        self.assertIn("черновик", prompt.casefold())

    @override_settings(AGENT_CHAT_API_BASE_URL="http://agent-forge.local")
    def test_prompt_includes_task_creation_api_when_token_is_issued(self):
        self.agent.chat_api_token = "task-agent-token"
        self.agent.api_access_enabled = True
        self.agent.save(update_fields=("chat_api_token", "api_access_enabled"))
        task = ProjectTask.objects.create(
            project=self.project,
            title="Создать задачу ревью",
            description="Проверить pull request.",
            position=self.position,
            executor=self.agent,
        )
        prompt = _build_task_prompt(task, "task-api-step", "main")
        self.assertIn("http://agent-forge.local/api/v1/tasks/", prompt)
        self.assertIn("Authorization: Token task-agent-token", prompt)
        self.assertIn("executor_id", prompt)

    @override_settings(AGENT_CHAT_API_BASE_URL="http://agent-forge.local")
    def test_prompt_includes_capabilities_discovery_hint(self):
        self.agent.chat_api_token = "discovery-agent-token"
        self.agent.api_access_enabled = True
        self.agent.save(update_fields=("chat_api_token", "api_access_enabled"))
        task = ProjectTask.objects.create(
            project=self.project,
            title="Проверить discovery",
            description="Сверить эндпойнты.",
            position=self.position,
            executor=self.agent,
        )
        prompt = _build_task_prompt(task, "discovery-step", "main")
        self.assertIn("http://agent-forge.local/api/v1/capabilities/", prompt)
        self.assertIn("http://agent-forge.local/api/schema/", prompt)
        self.assertIn("Authorization: Token discovery-agent-token", prompt)

    def test_prompt_omits_discovery_hint_when_api_access_disabled(self):
        self.agent.chat_api_token = "disabled-agent-token"
        self.agent.api_access_enabled = False
        self.agent.save(update_fields=("chat_api_token", "api_access_enabled"))
        task = ProjectTask.objects.create(
            project=self.project,
            title="Без доступа",
            description="Проверка.",
            position=self.position,
            executor=self.agent,
        )
        prompt = _build_task_prompt(task, "disabled-step", "main")
        self.assertNotIn("/api/v1/capabilities/", prompt)
        self.assertNotIn("disabled-agent-token", prompt)

    def test_projectless_task_does_not_receive_project_memory(self):
        task = create_workflow_task(
            project=None,
            agent=self.agent,
            title="Личная задача",
        )
        prompt = _build_workflow_task_prompt(task)
        self.assertNotIn("ПАМЯТЬ ПРОЕКТА", prompt)
        self.assertNotIn("/memory/", prompt)
