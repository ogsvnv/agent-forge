"""Tests for company-wide tasks and position-based assignment."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from workflows.events import record_workflow_event
from workflows.models import WorkflowEvent, WorkflowStep
from workflows.orchestration import dispatch_ready_project_steps

from projects.models import Project, ProjectTask


class ProjectTaskApiTests(TestCase):
    """Verify task CRUD and required position-based executor assignment."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="task-admin",
            email="task-admin@example.com",
            password="test-pass-123",
        )
        self.client.force_login(user)
        self.position = AgentPosition.objects.create(name="Специалист по задачам")
        self.other_position = AgentPosition.objects.create(name="Другая должность")
        self.executor = AgentProfile.objects.create(
            slug="task-specialist",
            name="Исполнитель",
            initials="ИС",
            role=self.position.name,
            position=self.position,
            is_hired=True,
        )
        self.other_executor = AgentProfile.objects.create(
            slug="task-other",
            name="Другой сотрудник",
            initials="ДС",
            role=self.other_position.name,
            position=self.other_position,
            is_hired=True,
        )

    def _create_task(self, **overrides):
        payload = {
            "title": "Подготовить отчёт",
            "description": "Собрать результаты работы.",
            "position_id": self.position.pk,
            "executor_id": self.executor.slug,
        }
        payload.update(overrides)
        return self.client.post(
            reverse("project-task-list"),
            data=payload,
            content_type="application/json",
        )

    def test_create_task_requires_an_executor_and_position(self):
        response = self.client.post(
            reverse("project-task-list"),
            data={"title": "Новая задача"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_create_task_assigns_employee_from_selected_position(self):
        project = Project.objects.create(name="Тестовый проект")
        project.team_members.add(self.executor)

        response = self._create_task(project_id=str(project.pk))

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        self.assertEqual(task.title, "Подготовить отчёт")
        self.assertEqual(task.position, self.position)
        self.assertEqual(task.executor, self.executor)
        self.assertEqual(task.project, project)
        self.assertEqual(response.json()["task"]["executor"]["id"], self.executor.slug)

    def test_create_task_creates_workflow_and_sends_employee_instructions_to_dsh(self):
        self.executor.duties = "Подготавливает архитектурные решения."
        self.executor.instructions = "Сначала изучи документацию проекта."
        self.executor.save(update_fields=("duties", "instructions"))
        project = Project.objects.create(
            name="Проект задачи",
            repository_url="https://github.com/ogsvnv/agent-forge",
            default_branch="develop",
        )
        project.team_members.add(self.executor)

        with (
            patch("workflows.tasks.dispatch_project_workflows.delay") as schedule,
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self._create_task(project_id=str(project.pk))

        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        schedule.assert_called_once_with()
        task = ProjectTask.objects.get()
        step = task.workflow_step
        self.assertEqual(step.agent, self.executor)
        self.assertEqual(step.task, task)
        self.assertEqual(step.status, "queued")
        self.assertIn(self.executor.duties, step.prompt)
        self.assertIn(self.executor.instructions, step.prompt)
        self.assertIn("Подготовить отчёт", step.prompt)
        self.assertIn("Собрать результаты работы.", step.prompt)
        self.assertIn("git@github.com:ogsvnv/agent-forge.git", step.prompt)
        self.assertIn("Ветка-основа: develop", step.prompt)
        self.assertIn("AGENT_FORGE_RESULT", step.prompt)
        self.assertEqual(response.json()["task"]["workflow_step"]["id"], str(step.pk))

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            return_value="dsh-task-123",
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)

        self.assertEqual(enqueue.call_args.kwargs["step_id"], str(step.pk))
        self.assertEqual(enqueue.call_args.kwargs["project_id"], str(project.pk))
        self.assertIn(self.executor.instructions, enqueue.call_args.kwargs["prompt"])
        self.assertIn("Подготовить отчёт", enqueue.call_args.kwargs["prompt"])
        task.refresh_from_db()
        step.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)
        self.assertEqual(step.celery_task_id, "dsh-task-123")

    def test_executor_is_locked_until_dsh_reports_a_terminal_event(self):
        response = self._create_task()
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        step = task.workflow_step

        duplicate_while_queued = self._create_task(title="Вторая задача в очереди")
        self.assertEqual(duplicate_while_queued.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(ProjectTask.objects.count(), 1)

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.started",
            message="DSH приступил к выполнению.",
            external_id="task-lock-started",
        )
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="approval.required",
            message="Ожидается подтверждение.",
            external_id="task-lock-waiting",
        )
        task.refresh_from_db()
        step.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.BLOCKED)
        self.assertEqual(step.status, "waiting")

        duplicate = self._create_task(title="Вторая задача")
        self.assertEqual(duplicate.status_code, HTTPStatus.CONFLICT)
        self.assertEqual(ProjectTask.objects.count(), 1)

        manual_completion = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"status": ProjectTask.Status.COMPLETED},
            content_type="application/json",
        )
        self.assertEqual(manual_completion.status_code, HTTPStatus.CONFLICT)
        delete_response = self.client.delete(
            reverse("project-task-detail", kwargs={"task_id": task.pk})
        )
        self.assertEqual(delete_response.status_code, HTTPStatus.CONFLICT)

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Работа завершена.",
            payload={"result": "Готовый результат."},
            external_id="task-lock-completed",
        )
        task.refresh_from_db()
        step.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.COMPLETED)
        self.assertEqual(step.status, "succeeded")

        next_task = self._create_task(title="Задача после завершения")
        self.assertEqual(next_task.status_code, HTTPStatus.CREATED)
        self.assertEqual(ProjectTask.objects.count(), 2)

    def test_dispatcher_picks_up_existing_pending_task_without_workflow(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Уже созданная задача",
            description="Передать её в DSH после обновления приложения.",
        )

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            return_value="legacy-dsh-task",
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)

        task.refresh_from_db()
        step = task.workflow_step
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)
        self.assertEqual(step.status, "queued")
        self.assertIn("Уже созданная задача", step.prompt)
        self.assertIn("Передать её в DSH после обновления приложения.", step.prompt)
        enqueue.assert_called_once()
        self.assertEqual(enqueue.call_args.kwargs["step_id"], str(step.pk))

    @override_settings(DSH_SLOT=1)
    def test_dispatcher_allows_only_one_active_dsh_session_and_reuses_slot(self):
        first = self._create_task(title="Первая задача")
        second = self._create_task(
            title="Вторая задача",
            position_id=self.other_position.pk,
            executor_id=self.other_executor.slug,
        )
        self.assertEqual(first.status_code, HTTPStatus.CREATED)
        self.assertEqual(second.status_code, HTTPStatus.CREATED)

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=lambda **kwargs: kwargs["task_id"],
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)
            self.assertEqual(
                WorkflowStep.objects.exclude(celery_task_id="").count(),
                1,
            )
            self.assertEqual(dispatch_ready_project_steps(), 0)
            self.assertEqual(enqueue.call_count, 1)

            first_step = WorkflowStep.objects.get(task_id=first.json()["task"]["id"])
            record_workflow_event(
                step_id=first_step.pk,
                source=WorkflowEvent.Source.DSH,
                event_type="dsh.completed",
                message="Первая задача завершена.",
                external_id="slot-one-completed",
            )

            self.assertEqual(dispatch_ready_project_steps(), 1)
            self.assertEqual(
                WorkflowStep.objects.exclude(celery_task_id="").count(),
                2,
            )
            self.assertEqual(enqueue.call_count, 2)

    @override_settings(DSH_SLOT=2)
    def test_dispatcher_uses_two_configured_dsh_slots(self):
        first = self._create_task(title="Первая задача")
        second = self._create_task(
            title="Вторая задача",
            position_id=self.other_position.pk,
            executor_id=self.other_executor.slug,
        )
        self.assertEqual(first.status_code, HTTPStatus.CREATED)
        self.assertEqual(second.status_code, HTTPStatus.CREATED)

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=lambda **kwargs: kwargs["task_id"],
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 2)

        self.assertEqual(enqueue.call_count, 2)
        self.assertEqual(
            WorkflowStep.objects.exclude(celery_task_id="").count(),
            2,
        )

    @override_settings(DSH_SLOT=2)
    def test_dispatcher_allows_parallel_tasks_for_the_same_project(self):
        project = Project.objects.create(name="Общий проект")
        project.team_members.set([self.executor, self.other_executor])
        first = self._create_task(project_id=str(project.pk))
        second = self._create_task(
            project_id=str(project.pk),
            title="Вторая задача того же проекта",
            position_id=self.other_position.pk,
            executor_id=self.other_executor.slug,
        )
        self.assertEqual(first.status_code, HTTPStatus.CREATED)
        self.assertEqual(second.status_code, HTTPStatus.CREATED)

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=lambda **kwargs: kwargs["task_id"],
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 2)

        self.assertEqual(enqueue.call_count, 2)
        self.assertEqual(
            [call.kwargs["project_id"] for call in enqueue.call_args_list],
            [str(project.pk), str(project.pk)],
        )
        for response in (first, second):
            step = WorkflowStep.objects.get(task_id=response.json()["task"]["id"])
            self.assertTrue(step.celery_task_id)

    def test_regular_task_persists_repository_metadata_to_its_project(self):
        project = Project.objects.create(name="Проект без репозитория")
        project.team_members.add(self.executor)
        response = self._create_task(project_id=str(project.pk))
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        step = ProjectTask.objects.get().workflow_step

        result = (
            "Репозиторий создан.\n<!-- AGENT_FORGE_RESULT: "
            '{"repository_url": "https://github.com/ogsvnv/new-project", '
            '"default_branch": "main", "branch": "agent-forge/task", '
            '"commit_sha": "commit-456"} -->'
        )
        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Задание завершено.",
            payload={"result": result},
            external_id="regular-task-created-repository",
        )

        project.refresh_from_db()
        self.assertEqual(
            project.repository_url,
            "https://github.com/ogsvnv/new-project",
        )
        self.assertEqual(project.default_branch, "main")

    def test_task_cannot_replace_registered_project_repository_metadata(self):
        project = Project.objects.create(
            name="Существующий проект",
            repository_url="https://github.com/ogsvnv/original-project",
            default_branch="develop",
        )
        project.team_members.add(self.executor)
        response = self._create_task(project_id=str(project.pk))
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        step = ProjectTask.objects.get().workflow_step

        result = (
            "<!-- AGENT_FORGE_RESULT: "
            '{"repository_url": "https://github.com/ogsvnv/other-project", '
            '"default_branch": "main"} -->'
        )
        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Задание завершено.",
            payload={"result": result},
            external_id="regular-task-reported-different-repository",
        )

        project.refresh_from_db()
        self.assertEqual(
            project.repository_url,
            "https://github.com/ogsvnv/original-project",
        )
        self.assertEqual(project.default_branch, "develop")

    def test_create_task_rejects_employee_outside_project_team(self):
        project = Project.objects.create(name="Ограниченная команда")

        response = self._create_task(project_id=str(project.pk))

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(ProjectTask.objects.exists())

    def test_create_task_rejects_employee_from_another_position(self):
        response = self._create_task(executor_id=self.other_executor.slug)

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_create_task_rejects_unavailable_employee(self):
        self.executor.is_on_vacation = True
        self.executor.save(update_fields=("is_on_vacation",))

        response = self._create_task()

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertEqual(ProjectTask.objects.count(), 0)

    def test_task_options_group_employees_by_position(self):
        response = self.client.get(reverse("project-task-options"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        positions = response.json()["positions"]
        self.assertEqual(len(positions), 2)
        self.assertEqual(positions[0]["id"], self.other_position.pk)
        self.assertEqual(positions[1]["employees"][0]["id"], self.executor.slug)

    def test_task_options_filter_employees_by_project_team(self):
        project = Project.objects.create(name="Проект исполнителей")
        project.team_members.add(self.executor)

        response = self.client.get(
            reverse("project-task-options"),
            {"project_id": str(project.pk)},
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        positions = response.json()["positions"]
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0]["id"], self.position.pk)
        self.assertEqual(
            [employee["id"] for employee in positions[0]["employees"]],
            [self.executor.slug],
        )

    def test_existing_task_can_be_edited_after_executor_leaves_project_team(self):
        project = Project.objects.create(name="Проект с прежним исполнителем")
        project.team_members.add(self.executor)
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            title="Существующая задача",
        )
        project.team_members.clear()

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"title": "Обновлённое название"},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.title, "Обновлённое название")

    def test_task_cannot_be_moved_to_project_without_its_executor(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Переносимая задача",
        )
        project = Project.objects.create(name="Чужой проект")

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"project_id": str(project.pk)},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        task.refresh_from_db()
        self.assertIsNone(task.project_id)

        project.team_members.add(self.executor)
        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"project_id": str(project.pk)},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.project_id, project.pk)

    def test_task_list_returns_project_and_executor(self):
        project = Project.objects.create(name="Проект списка")
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            title="Проверить API",
        )

        response = self.client.get(reverse("project-task-list"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["tasks"]
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["id"], task.pk)
        self.assertEqual(payload[0]["project"]["name"], project.name)
        self.assertEqual(payload[0]["position"]["name"], self.position.name)
        self.assertEqual(payload[0]["executor"]["name"], self.executor.name)

    def test_task_status_can_be_updated(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Проверить статус",
        )

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={"status": ProjectTask.Status.IN_PROGRESS},
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.status, ProjectTask.Status.IN_PROGRESS)

    def test_task_executor_can_only_be_changed_with_matching_position(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Переназначить",
        )

        response = self.client.patch(
            reverse("project-task-detail", kwargs={"task_id": task.pk}),
            data={
                "position_id": self.other_position.pk,
                "executor_id": self.other_executor.slug,
            },
            content_type="application/json",
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        task.refresh_from_db()
        self.assertEqual(task.position, self.other_position)
        self.assertEqual(task.executor, self.other_executor)

    def test_task_cannot_be_assigned_to_an_employee_who_was_dismissed(self):
        task_response = self._create_task()
        self.assertEqual(task_response.status_code, HTTPStatus.CREATED)

        response = self.client.delete(
            reverse("agent-detail", kwargs={"agent_slug": self.executor.slug})
        )

        self.assertEqual(response.status_code, HTTPStatus.CONFLICT)
        self.assertTrue(AgentProfile.objects.filter(pk=self.executor.pk).exists())

    def test_task_can_be_deleted(self):
        task = ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Удалить",
        )

        response = self.client.delete(reverse("project-task-detail", kwargs={"task_id": task.pk}))

        self.assertEqual(response.status_code, HTTPStatus.NO_CONTENT)
        self.assertFalse(ProjectTask.objects.filter(pk=task.pk).exists())

    def test_anonymous_user_cannot_access_tasks(self):
        self.client.logout()

        response = self.client.get(reverse("project-task-list"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

        detail_response = self.client.get(reverse("project-task-detail", kwargs={"task_id": 1}))
        self.assertEqual(detail_response.status_code, HTTPStatus.UNAUTHORIZED)

    def test_task_list_supports_status_filter_and_optional_pagination(self):
        pending_tasks = [
            ProjectTask.objects.create(
                position=self.position,
                executor=self.executor,
                title=f"Ожидающая задача {index}",
            )
            for index in range(2)
        ]
        ProjectTask.objects.create(
            position=self.position,
            executor=self.executor,
            title="Завершённая задача",
            status=ProjectTask.Status.COMPLETED,
        )

        response = self.client.get(
            reverse("project-task-list"),
            {"status": ProjectTask.Status.PENDING, "page": "1", "page_size": "1"},
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(len(payload["tasks"]), 1)
        self.assertIn(payload["tasks"][0]["id"], [task.pk for task in pending_tasks])
        self.assertEqual(
            payload["pagination"],
            {
                "page": 1,
                "page_size": 1,
                "total": 2,
                "pages": 2,
                "has_next": True,
                "has_previous": False,
            },
        )

    def test_task_list_rejects_invalid_status_and_pagination(self):
        cases = (
            ({"status": "unknown"}, HTTPStatus.BAD_REQUEST),
            ({"page": "zero"}, HTTPStatus.BAD_REQUEST),
            ({"page_size": "101"}, HTTPStatus.BAD_REQUEST),
            ({"page": "2", "page_size": "1"}, HTTPStatus.NOT_FOUND),
        )
        for params, expected_status in cases:
            with self.subTest(params=params):
                response = self.client.get(reverse("project-task-list"), params)
                self.assertEqual(response.status_code, expected_status)

    def test_task_detail_returns_task_by_id(self):
        project = Project.objects.create(name="Проект карточки")
        task = ProjectTask.objects.create(
            project=project,
            position=self.position,
            executor=self.executor,
            title="Прочитать задачу",
            description="Подробности задачи.",
        )

        response = self.client.get(reverse("project-task-detail", kwargs={"task_id": task.pk}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()["task"]
        self.assertEqual(payload["id"], task.pk)
        self.assertEqual(payload["title"], task.title)
        self.assertEqual(payload["description"], task.description)
        self.assertEqual(payload["project"]["id"], str(project.pk))
        self.assertEqual(payload["position"]["id"], self.position.pk)
        self.assertEqual(payload["executor"]["id"], self.executor.slug)
        self.assertEqual(payload["status"], task.status)

    def test_task_detail_includes_recent_workflow_events(self):
        response = self._create_task()
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        step = task.workflow_step

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.tool_call",
            message='Инструмент: bash({"command":"git status"})',
            payload={"tool_name": "bash"},
            external_id="task-detail-tool-call",
        )

        response = self.client.get(reverse("project-task-detail", kwargs={"task_id": task.pk}))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        events = response.json()["task"]["workflow_step"]["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_type"], "dsh.tool_call")
        self.assertEqual(events[0]["message"], 'Инструмент: bash({"command":"git status"})')
        self.assertEqual(events[0]["id"], str(step.events.get().pk))

    def test_task_detail_returns_404_for_unknown_id(self):
        response = self.client.get(reverse("project-task-detail", kwargs={"task_id": 999999}))

        self.assertEqual(response.status_code, HTTPStatus.NOT_FOUND)


class TokenTaskCreationTests(TestCase):
    """Agents with an API token can create tasks (e.g. developer -> reviewer)."""

    def setUp(self):
        user = get_user_model().objects.create_user(
            username="token-agent", password="test-pass-123"
        )
        self.author = AgentProfile.objects.create(
            slug="token-agent",
            name="Автор по токену",
            initials="АТ",
            role="Разработчик",
            position=AgentPosition.objects.create(name="Разработчик по токену"),
            is_hired=True,
            user=user,
            chat_api_token="token-agent-123",
            api_access_enabled=True,
        )
        self.position = AgentPosition.objects.create(name="Ревьювер по токену")
        self.executor = AgentProfile.objects.create(
            slug="token-reviewer",
            name="Ревьювер по токену",
            initials="РТ",
            role=self.position.name,
            position=self.position,
            is_hired=True,
        )
        self.project = Project.objects.create(name="Проект токена")
        self.project.team_members.add(self.executor)

    def test_create_task_with_agent_token(self):
        response = self.client.post(
            reverse("project-task-list"),
            data={
                "title": "Ревью PR",
                "description": "Проверить pull request.",
                "project_id": str(self.project.pk),
                "position_id": self.position.pk,
                "executor_id": self.executor.slug,
            },
            content_type="application/json",
            HTTP_AUTHORIZATION="Token token-agent-123",
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        self.assertEqual(ProjectTask.objects.get().executor, self.executor)

    def test_task_options_with_agent_token(self):
        response = self.client.get(
            reverse("project-task-options"),
            {"project_id": str(self.project.pk)},
            HTTP_AUTHORIZATION="Token token-agent-123",
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)
        self.assertIn(self.executor.slug, str(response.json()))

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_chat_api_is_exempt_from_https_redirect(self):
        # DSH agents talk to the chat API over plain HTTP on loopback;
        # a 301 to HTTPS would hang on the TLS handshake (nothing
        # terminates TLS on 127.0.0.1:18000).
        response = self.client.get(
            reverse("project-task-list"),
            HTTP_AUTHORIZATION="Token token-agent-123",
        )
        self.assertEqual(response.status_code, HTTPStatus.OK)

    def test_create_task_rejects_unknown_token(self):
        response = self.client.post(
            reverse("project-task-list"),
            data={"title": "x", "description": "y"},
            content_type="application/json",
            HTTP_AUTHORIZATION="Token unknown-token",
        )
        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)

    def _create_scheduled_task(self, scheduled_at):
        return self.client.post(
            reverse("project-task-list"),
            data={
                "title": "Отложенная задача",
                "description": "Запустить позже.",
                "project_id": str(self.project.pk),
                "position_id": self.position.pk,
                "executor_id": self.executor.slug,
                "scheduled_at": scheduled_at,
            },
            content_type="application/json",
            HTTP_AUTHORIZATION="Token token-agent-123",
        )

    def test_create_task_with_future_scheduled_at(self):
        scheduled_at = timezone.now() + timezone.timedelta(hours=2)
        response = self._create_scheduled_task(scheduled_at.isoformat())
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        self.assertEqual(task.scheduled_at, scheduled_at)
        self.assertEqual(response.json()["task"]["scheduled_at"], scheduled_at.isoformat())

    def test_create_task_rejects_past_scheduled_at(self):
        response = self._create_scheduled_task(
            (timezone.now() - timezone.timedelta(minutes=5)).isoformat()
        )
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(ProjectTask.objects.exists())

    def test_create_task_rejects_naive_scheduled_at(self):
        response = self._create_scheduled_task("2027-01-02T15:00:00")
        self.assertEqual(response.status_code, HTTPStatus.BAD_REQUEST)
        self.assertFalse(ProjectTask.objects.exists())

    def test_scheduled_task_not_dispatched_until_due(self):
        response = self._create_scheduled_task(
            (timezone.now() + timezone.timedelta(hours=1)).isoformat()
        )
        self.assertEqual(response.status_code, HTTPStatus.CREATED)
        task = ProjectTask.objects.get()
        step = task.workflow_step

        with patch("workflows.orchestration.enqueue_dsh_execution") as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 0)
            enqueue.assert_not_called()

        step.refresh_from_db()
        self.assertEqual(step.status, WorkflowStep.Status.QUEUED)
        self.assertEqual(step.celery_task_id, "")

        ProjectTask.objects.filter(pk=task.pk).update(
            scheduled_at=timezone.now() - timezone.timedelta(minutes=1)
        )
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            return_value="dsh-task-scheduled",
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)
            enqueue.assert_called_once()

        step.refresh_from_db()
        self.assertEqual(step.celery_task_id, "dsh-task-scheduled")
