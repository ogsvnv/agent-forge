"""Tests for workflow persistence and live office projections."""

from http import HTTPStatus
from unittest.mock import patch

from agents.models import AgentPosition, AgentProfile
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from projects.models import Project

from workflows.client import enqueue_dsh_execution
from workflows.events import record_workflow_event
from workflows.models import ChatMessage, WorkflowEvent, WorkflowRun, WorkflowStep, WorkflowTask
from workflows.orchestration import (
    _build_workflow_task_prompt,
    _dispatch_step,
    create_workflow_task,
    dispatch_ready_project_steps,
    dispatch_ready_workflow_tasks,
    normalize_github_repository_url,
)
from workflows.pipeline import PROJECT_PIPELINE
from workflows.signals import on_task_postrun, on_task_prerun


class OfficeApiTests(TestCase):
    """Verify that the office is built from persisted employee records."""

    def setUp(self):
        user = get_user_model().objects.create_superuser(
            username="office-admin", email="office@example.com", password="test-pass-123"
        )
        self.client.force_login(user)

    def test_office_shows_only_director_until_employees_are_hired(self):
        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        payload = response.json()
        self.assertEqual(payload["counts"]["total"], 1)
        self.assertEqual(payload["counts"]["working"], 0)
        self.assertEqual(payload["counts"]["review"], 0)
        self.assertEqual({agent["id"] for agent in payload["agents"]}, {"director"})
        director = payload["agents"][0]
        self.assertEqual(director["name"], "Директор")
        self.assertEqual(payload["events"], [])

    def _hire_employee(self, slug, workflow_key):
        position = AgentPosition.objects.get(workflow_key=workflow_key)
        return AgentProfile.objects.create(
            slug=slug,
            name=f"Сотрудник {slug}",
            initials="СО",
            role=position.name,
            position=position,
            is_hired=True,
        )

    def test_office_reflects_active_workflow_step(self):
        agent = self._hire_employee("office-developer", "developer")
        run = WorkflowRun.objects.create(title="Подключить live office")
        step = WorkflowStep.objects.create(
            run=run,
            agent=agent,
            key="implement",
            title="Подключить API офиса",
        )

        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.started",
            message="DSH приступил к реализации.",
            external_id="evt-start-1",
        )

        payload = self.client.get(reverse("office-summary")).json()
        developer = next(item for item in payload["agents"] if item["id"] == "office-developer")
        self.assertEqual(developer["state"], "working")
        self.assertEqual(developer["status"], "В работе")
        self.assertEqual(developer["task"], "DSH приступил к реализации.")
        self.assertEqual(payload["counts"]["working"], 1)

    def test_office_includes_agent_chat_messages_in_feed(self):
        agent = self._hire_employee("office-chatter", "developer")
        agent_user = get_user_model().objects.create_user(
            username="office-chatter", email="chatter@example.com", password="test-pass-123"
        )
        agent.user = agent_user
        agent.save(update_fields=("user",))
        ChatMessage.objects.create(author=agent_user, text="Я начал работу над задачей.")

        payload = self.client.get(reverse("office-summary")).json()
        chat_events = [
            event for event in payload["events"] if event["event_type"] == "chat.message"
        ]
        self.assertEqual(len(chat_events), 1)
        self.assertEqual(chat_events[0]["agent"], "Сотрудник office-chatter")
        self.assertEqual(chat_events[0]["message"], "Я начал работу над задачей.")

    def test_office_shows_vacation_status_for_idle_employee(self):
        agent = self._hire_employee("office-vacation", "developer")
        agent.is_on_vacation = True
        agent.save(update_fields=("is_on_vacation",))

        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        developer = next(
            item for item in response.json()["agents"] if item["id"] == "office-vacation"
        )
        self.assertTrue(developer["is_on_vacation"])
        self.assertEqual(developer["status"], "В отпуске")
        self.assertEqual(developer["task"], "Новые задания не назначаются.")

    def test_office_chat_returns_event_author_message_and_workflow_context(self):
        agent = self._hire_employee("office-architect", "architect")
        run = WorkflowRun.objects.create(title="Подготовить архитектуру Agent Forge")
        step = WorkflowStep.objects.create(
            run=run,
            agent=agent,
            key="design",
            title="Изучить структуру репозитория",
        )
        event = record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.message",
            message="Изучил структуру репозитория и подготовил выводы.",
            external_id="chat-message-1",
        )

        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.OK)
        message = response.json()["events"][0]
        self.assertEqual(message["id"], str(event.pk))
        self.assertEqual(message["agent"], agent.name)
        self.assertEqual(message["role"], agent.role)
        self.assertEqual(
            message["message"],
            "Изучил структуру репозитория и подготовил выводы.",
        )
        self.assertEqual(message["run_title"], run.title)
        self.assertEqual(message["step_title"], step.title)
        self.assertEqual(message["event_type"], "dsh.message")
        self.assertEqual(message["source"], WorkflowEvent.Source.DSH)
        self.assertEqual(message["source_label"], "DSH")

    def test_office_lists_only_selected_project_team_and_events(self):
        shared = self._hire_employee("shared-project-employee", "architect")
        first_only = self._hire_employee("first-project-employee", "developer")
        first_project = Project.objects.create(name="Первый проект")
        second_project = Project.objects.create(name="Второй проект")
        first_project.team_members.set([shared, first_only])
        second_project.team_members.set([shared])

        second_step = WorkflowStep.objects.create(
            run=second_project.workflow_run,
            agent=shared,
            key="second-project-step",
            title="Работа второго проекта",
        )
        record_workflow_event(
            step_id=second_step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Сообщение второго проекта.",
            external_id="office-project-two-message",
        )
        first_step = WorkflowStep.objects.create(
            run=first_project.workflow_run,
            agent=shared,
            key="first-project-step",
            title="Работа первого проекта",
        )
        record_workflow_event(
            step_id=first_step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.message",
            message="Сообщение первого проекта.",
            external_id="office-project-one-message",
        )

        first_response = self.client.get(
            reverse("office-summary"),
            {"project_id": str(first_project.pk)},
        )
        second_response = self.client.get(
            reverse("office-summary"),
            {"project_id": str(second_project.pk)},
        )

        self.assertEqual(first_response.status_code, HTTPStatus.OK)
        first_payload = first_response.json()
        self.assertEqual(
            {agent["id"] for agent in first_payload["agents"]},
            {shared.slug, first_only.slug},
        )
        self.assertEqual(first_payload["selected_project"]["id"], str(first_project.pk))
        self.assertEqual(
            [event["message"] for event in first_payload["events"]],
            ["Сообщение первого проекта."],
        )

        self.assertEqual(second_response.status_code, HTTPStatus.OK)
        second_payload = second_response.json()
        self.assertEqual(
            {agent["id"] for agent in second_payload["agents"]},
            {shared.slug},
        )
        self.assertEqual(
            [event["message"] for event in second_payload["events"]],
            ["Сообщение второго проекта."],
        )

    def test_office_reflects_active_workflow_task_for_the_selected_project(self):
        agent = self._hire_employee("office-workflow-task", "developer")
        project = Project.objects.create(name="Проект с WorkflowTask")
        other_project = Project.objects.create(name="Другой проект")
        project.team_members.add(agent)
        other_project.team_members.add(agent)
        WorkflowTask.objects.create(
            project=project,
            agent=agent,
            title="Реализовать функцию",
            last_message="Выполняется реализация.",
            status=WorkflowTask.Status.RUNNING,
        )

        response = self.client.get(
            reverse("office-summary"),
            {"project_id": str(project.pk)},
        )

        self.assertEqual(response.status_code, HTTPStatus.OK)
        developer = next(item for item in response.json()["agents"] if item["id"] == agent.slug)
        self.assertEqual(developer["state"], "working")
        self.assertEqual(developer["status"], "В работе")
        self.assertEqual(developer["task"], "Выполняется реализация.")
        self.assertEqual(response.json()["counts"]["working"], 1)

        other_response = self.client.get(
            reverse("office-summary"),
            {"project_id": str(other_project.pk)},
        )
        other_developer = next(
            item for item in other_response.json()["agents"] if item["id"] == agent.slug
        )
        self.assertEqual(other_developer["state"], "working")
        self.assertEqual(other_developer["status"], "Занят другой задачей")
        self.assertEqual(
            other_developer["task"],
            "Сотрудник выполняет задачу вне выбранного проекта.",
        )

    def test_office_defaults_to_the_most_recent_project(self):
        Project.objects.create(name="Старый проект")
        newest = Project.objects.create(name="Новый проект")

        payload = self.client.get(reverse("office-summary")).json()

        self.assertEqual(payload["selected_project"]["id"], str(newest.pk))
        self.assertEqual(payload["projects"][0]["id"], str(newest.pk))


class OfficeApiAuthenticationTests(TestCase):
    """Ensure the live office snapshot is private."""

    def test_office_requires_login(self):
        response = self.client.get(reverse("office-summary"))

        self.assertEqual(response.status_code, HTTPStatus.UNAUTHORIZED)


class WorkflowEventTests(TestCase):
    """Verify event idempotency and state transitions."""

    def setUp(self):
        self.agent = AgentProfile.objects.get(slug="architect")
        self.run = WorkflowRun.objects.create(title="Тест workflow")
        self.step = WorkflowStep.objects.create(
            run=self.run,
            agent=self.agent,
            key="design",
            title="Спроектировать решение",
        )

    def test_dsh_event_is_persisted_and_moves_step_to_review(self):
        event = record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="review.started",
            message="Результат передан на ревью.",
            payload={"session_id": "session-123"},
            external_id="dsh-event-1",
        )

        self.step.refresh_from_db()
        self.run.refresh_from_db()
        self.assertEqual(event.source, WorkflowEvent.Source.DSH)
        self.assertEqual(self.step.status, WorkflowStep.Status.REVIEW)
        self.assertEqual(self.run.status, WorkflowRun.Status.WAITING)
        self.assertEqual(self.step.last_message, "Результат передан на ревью.")
        self.assertEqual(self.step.dsh_session_id, "session-123")

    def test_duplicate_external_event_does_not_create_duplicate(self):
        kwargs = {
            "step_id": self.step.pk,
            "source": WorkflowEvent.Source.DSH,
            "event_type": "dsh.progress",
            "message": "Выполняется.",
            "external_id": "same-event-id",
        }
        first = record_workflow_event(**kwargs)
        second = record_workflow_event(**kwargs)

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(WorkflowEvent.objects.count(), 1)

    def test_successful_celery_step_updates_run_and_finishes_step(self):
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.CELERY,
            event_type="task.started",
            payload={"task_id": "task-1"},
            external_id="task-1:started",
        )
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.CELERY,
            event_type="task.succeeded",
            payload={"task_id": "task-1"},
            external_id="task-1:succeeded",
        )

        self.step.refresh_from_db()
        self.run.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)
        self.assertEqual(self.step.celery_task_id, "task-1")
        self.assertIsNotNone(self.step.started_at)
        self.assertIsNotNone(self.step.finished_at)
        self.assertEqual(self.run.status, WorkflowRun.Status.SUCCEEDED)

    def test_celery_lifecycle_signals_are_scoped_to_workflow_tasks(self):
        sender = type("TrackedTask", (), {"name": "workflow.execute"})()
        signal_kwargs = {"kwargs": {"workflow_step_id": str(self.step.pk)}}

        on_task_prerun(sender, "celery-task-1", **signal_kwargs)
        on_task_postrun(sender, "celery-task-1", state="SUCCESS", **signal_kwargs)

        self.step.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)
        self.assertEqual(self.step.celery_task_id, "celery-task-1")
        self.assertEqual(self.step.events.count(), 2)

    def test_terminal_step_does_not_return_to_running(self):
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
        )
        record_workflow_event(
            step_id=self.step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.progress",
            message="Late progress event.",
        )

        self.step.refresh_from_db()
        self.assertEqual(self.step.status, WorkflowStep.Status.SUCCEEDED)


class WorkflowStepConstraintTests(TestCase):
    """Ensure one employee cannot occupy two active steps at once."""

    def test_agent_cannot_have_two_active_steps(self):
        agent = AgentProfile.objects.get(slug="reviewer")
        first_run = WorkflowRun.objects.create(title="Первый запуск")
        second_run = WorkflowRun.objects.create(title="Второй запуск")
        WorkflowStep.objects.create(
            run=first_run,
            agent=agent,
            key="review",
            title="Проверить изменения",
        )

        with self.assertRaises(IntegrityError), transaction.atomic():
            WorkflowStep.objects.create(
                run=second_run,
                agent=agent,
                key="review",
                title="Второе ревью",
            )


class ProjectWorkflowOrchestrationTests(TestCase):
    """Verify DSH dispatch, result handoff, and persisted project metadata."""

    def setUp(self):
        AgentProfile.objects.filter(slug__in=[step.agent_slug for step in PROJECT_PIPELINE]).update(
            is_hired=True
        )
        self.project = Project.objects.create(
            name="Agent Forge automation",
            description="Build an AI development company.",
            repository_url="https://github.com/ogsvnv/agent-forge",
            default_branch="main",
        )
        self.project.team_members.set(AgentProfile.objects.filter(is_hired=True, is_active=True))
        self.run = self.project.workflow_run

    @staticmethod
    def _enqueue(**kwargs):
        return kwargs["task_id"]

    def _dispatch_one(self):
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            return dispatch_ready_project_steps()

    def _complete(self, step, result):
        return record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message=result[:500],
            payload={
                "result": (
                    f"{result}\n<!-- AGENT_FORGE_RESULT: "
                    f'{{"branch":"agent-forge/workflow-{step.pk}",'
                    f'"commit_sha":"commit-{step.key}"}} -->'
                ),
            },
            external_id=f"pipeline:{step.pk}:completed",
        )

    def test_independent_sessions_of_same_project_can_dispatch_in_parallel(self):
        architect = AgentProfile.objects.get(slug="architect")
        developer = AgentProfile.objects.get(slug="developer")
        first = WorkflowStep.objects.create(
            run=self.run,
            agent=architect,
            key="parallel-architect",
            title="Analyze the repository",
        )
        second = WorkflowStep.objects.create(
            run=self.run,
            agent=developer,
            key="parallel-developer",
            title="Implement an independent change",
        )

        with (
            self.settings(DSH_SLOT=2),
            patch(
                "workflows.orchestration.enqueue_dsh_execution",
                side_effect=self._enqueue,
            ) as enqueue,
        ):
            self.assertTrue(_dispatch_step(str(first.pk)))
            self.assertTrue(_dispatch_step(str(second.pk)))

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertTrue(first.celery_task_id)
        self.assertTrue(second.celery_task_id)
        self.assertEqual(enqueue.call_count, 2)

    def test_project_waits_when_required_position_has_no_hired_employee(self):
        AgentProfile.objects.filter(slug="project-manager").update(is_hired=False)

        self.assertEqual(self._dispatch_one(), 0)
        self.assertFalse(self.run.steps.exists())
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.WAITING)

    def test_pipeline_uses_hired_employee_with_matching_position(self):
        template = AgentProfile.objects.get(slug="project-manager")
        template.is_hired = False
        template.save(update_fields=("is_hired",))
        position = template.position
        hired = AgentProfile.objects.create(
            slug="real-project-manager",
            name="Анна Менеджер",
            initials="АМ",
            role=position.name,
            position=position,
            is_hired=True,
            sort_order=1,
        )
        self.project.team_members.add(hired)

        self.assertEqual(self._dispatch_one(), 1)
        self.assertEqual(self.run.steps.get(key="intake").agent, hired)

    def test_project_waits_when_next_employee_is_on_vacation_and_resumes_after_return(self):
        project_manager = AgentProfile.objects.get(slug="project-manager")
        project_manager.is_on_vacation = True
        project_manager.save(update_fields=("is_on_vacation",))

        self.assertEqual(self._dispatch_one(), 0)
        self.assertFalse(self.run.steps.exists())
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.WAITING)

        project_manager.is_on_vacation = False
        project_manager.save(update_fields=("is_on_vacation",))
        self.assertEqual(self._dispatch_one(), 1)

        step = self.run.steps.get(key="intake")
        self.assertEqual(step.agent, project_manager)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.RUNNING)

    def test_queued_workflow_step_is_not_sent_to_dsh_during_vacation(self):
        developer = AgentProfile.objects.get(slug="developer")
        developer.is_on_vacation = True
        developer.save(update_fields=("is_on_vacation",))
        step = WorkflowStep.objects.create(
            run=self.run,
            agent=developer,
            key="implementation",
            title="Реализовать изменения",
            status=WorkflowStep.Status.QUEUED,
        )

        self.assertEqual(self._dispatch_one(), 0)
        step.refresh_from_db()
        self.assertEqual(step.status, WorkflowStep.Status.QUEUED)
        self.assertEqual(step.celery_task_id, "")
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.WAITING)

        developer.is_on_vacation = False
        developer.save(update_fields=("is_on_vacation",))
        self.assertEqual(self._dispatch_one(), 1)
        step.refresh_from_db()
        self.assertTrue(step.celery_task_id)
        self.run.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.RUNNING)

    def test_first_project_step_is_assigned_to_project_manager(self):
        self.assertEqual(self._dispatch_one(), 1)

        step = self.run.steps.get()
        self.assertEqual(step.key, "intake")
        self.assertEqual(step.agent.slug, "project-manager")
        self.assertEqual(step.base_branch, "main")
        self.assertIn("Build an AI development company.", step.prompt)
        self.assertEqual(step.celery_task_id, f"workflow-step-{step.pk}")
        self.assertTrue(
            WorkflowEvent.objects.filter(
                step=step,
                source=WorkflowEvent.Source.SYSTEM,
                event_type="step.assigned",
            ).exists()
        )

    def test_personal_agents_md_instructions_are_passed_to_dsh(self):
        developer = AgentProfile.objects.get(slug="developer")
        developer.instructions = "# My custom role\n\nUse pytest and Ruff."
        developer.save(update_fields=("instructions",))

        for definition in PROJECT_PIPELINE[:3]:
            self.assertEqual(self._dispatch_one(), 1)
            previous = self.run.steps.get(key=definition.key)
            self._complete(previous, f"Done {definition.key}")

        self.assertEqual(self._dispatch_one(), 1)
        step = self.run.steps.get(key="implementation")
        self.assertIn("ПЕРСОНАЛЬНАЯ ИНСТРУКЦИЯ СОТРУДНИКА", step.prompt)
        self.assertIn("# My custom role", step.prompt)
        self.assertIn("Use pytest and Ruff.", step.prompt)

    def test_architect_receives_project_manager_result_and_branch(self):
        self._dispatch_one()
        intake = self.run.steps.get(key="intake")
        self._complete(intake, "Цель и критерии приёмки проекта.")

        self.assertEqual(self._dispatch_one(), 1)
        architect = self.run.steps.get(key="architecture")
        self.assertEqual(architect.agent.slug, "architect")
        self.assertEqual(architect.base_branch, f"agent-forge/workflow-{intake.pk}")
        self.assertIn("Цель и критерии приёмки проекта.", architect.prompt)

    def test_pipeline_dispatches_all_employees_and_completes_project(self):
        results = {
            "intake": "Требования и критерии приёмки подготовлены.",
            "architecture": "Архитектура и технический план подготовлены.",
            "planning": "План работ и задачи разработчика подготовлены.",
            "implementation": "Изменения реализованы, тесты разработчика выполнены.",
            "review": "Блокирующих замечаний нет.",
            "testing": "Автоматические проверки завершились успешно.",
            "release": "Итоговый отчёт подготовлен.",
        }

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            for definition in PROJECT_PIPELINE:
                self.assertEqual(dispatch_ready_project_steps(), 1)
                step = self.run.steps.get(key=definition.key)
                self.assertEqual(step.agent.slug, definition.agent_slug)
                self._complete(step, results[definition.key])

        self.run.refresh_from_db()
        self.project.refresh_from_db()
        self.assertEqual(self.run.status, WorkflowRun.Status.SUCCEEDED)
        self.assertEqual(self.project.status, Project.Status.COMPLETED)
        self.assertEqual(self.run.steps.count(), len(PROJECT_PIPELINE))

    def test_reviewer_and_qa_results_are_not_interpreted_by_python_markers(self):
        for slug, key, sequence in (
            ("reviewer", "review", 50),
            ("tester", "testing", 60),
        ):
            step = WorkflowStep.objects.create(
                run=self.run,
                agent=AgentProfile.objects.get(slug=slug),
                key=key,
                title=f"Run {key}",
                sequence=sequence,
            )
            event = record_workflow_event(
                step_id=step.pk,
                source=WorkflowEvent.Source.DSH,
                event_type="dsh.completed",
                message=f"DSH вернул результат {key}.",
                payload={"result": f"Результат {key} без специального маркера."},
                external_id=f"{key}-result-without-marker",
            )
            step.refresh_from_db()
            self.assertEqual(event.event_type, "dsh.completed")
            self.assertEqual(step.status, WorkflowStep.Status.SUCCEEDED)
            self.assertIn(f"Результат {key}", step.result)

    def test_project_without_repository_dispatches_project_manager_to_create_one(self):
        project = self.project
        project.repository_url = ""
        project.save(update_fields=("repository_url",))
        run = self.run

        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ) as enqueue:
            self.assertEqual(dispatch_ready_project_steps(), 1)

        step = run.steps.get(key="intake")
        self.assertEqual(step.agent.slug, "project-manager")
        self.assertNotIn("repository_url", enqueue.call_args.kwargs)
        self.assertNotIn("create_repository", enqueue.call_args.kwargs)
        self.assertIn("gh repo create", enqueue.call_args.kwargs["prompt"])
        self.assertIn("Ты Project Manager", enqueue.call_args.kwargs["prompt"])
        run.refresh_from_db()
        self.assertEqual(run.status, WorkflowRun.Status.RUNNING)

    def test_dsh_result_persists_repository_url_and_default_branch(self):
        project = self.project
        project.repository_url = ""
        project.save(update_fields=("repository_url",))
        run = self.run
        with patch(
            "workflows.orchestration.enqueue_dsh_execution",
            side_effect=self._enqueue,
        ):
            self.assertEqual(dispatch_ready_project_steps(), 1)
        step = run.steps.get(key="intake")

        result = (
            "Создан приватный GitHub-репозиторий и README.md.\n"
            "<!-- AGENT_FORGE_RESULT: "
            '{"repository_url": "https://github.com/ogsvnv/project-without-repository", '
            '"default_branch": "master", '
            '"branch": "agent-forge/workflow-intake", '
            '"commit_sha": "commit-123"} -->'
        )
        record_workflow_event(
            step_id=step.pk,
            source=WorkflowEvent.Source.DSH,
            event_type="dsh.completed",
            message="Project Manager завершил постановку.",
            payload={"result": result},
            external_id="repository-created-1",
        )

        project.refresh_from_db()
        self.assertEqual(
            project.repository_url,
            "https://github.com/ogsvnv/project-without-repository",
        )
        self.assertEqual(project.default_branch, "master")

    def test_github_repository_urls_are_normalized_to_ssh(self):
        self.assertEqual(
            normalize_github_repository_url("https://github.com/owner/repository"),
            "git@github.com:owner/repository.git",
        )
        self.assertEqual(
            normalize_github_repository_url("ssh://git@github.com/owner/repository.git"),
            "git@github.com:owner/repository.git",
        )
        with self.assertRaises(ValueError):
            normalize_github_repository_url("https://gitlab.com/owner/repository")


class DshDispatchTests(TestCase):
    """Verify dispatch uses the isolated DSH queue."""

    def test_dispatch_sends_execution_to_dsh_queue(self):
        with patch("workflows.client.app.send_task") as send_task:
            send_task.return_value.id = "dsh-task-123"
            task_id = enqueue_dsh_execution(
                step_id="d8c5a9b5-5c1e-49a6-b0d8-bc37e5c7a25c",
                prompt="Implement the requested change.",
                project_id="b7e5d50b-1e4b-4dd9-9cde-ff2ff3f4877c",
                model="example-model",
            )

        self.assertEqual(task_id, "dsh-task-123")
        self.assertEqual(
            send_task.call_args.kwargs["kwargs"]["project_id"],
            "b7e5d50b-1e4b-4dd9-9cde-ff2ff3f4877c",
        )
        self.assertEqual(send_task.call_args.kwargs["queue"], "dsh")
        self.assertEqual(
            send_task.call_args.args[0],
            "dsh_worker.tasks.execute_workflow_step",
        )


class WorkflowTaskDispatchTests(TestCase):
    """Verify dependency-aware dispatch of workflow tasks."""

    def setUp(self):
        self.agent = AgentProfile.objects.create(
            slug="task-developer",
            name="Task Developer",
            initials="TD",
            role="Developer",
            is_hired=True,
        )
        self.project = Project.objects.create(name="Task dispatch project")
        self.project.team_members.add(self.agent)

    def test_prompt_includes_chat_token_when_issued(self):
        self.agent.chat_api_token = "agent-token-123"
        self.agent.api_access_enabled = True
        self.agent.save(update_fields=("chat_api_token", "api_access_enabled"))
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Token prompt",
        )

        prompt = _build_workflow_task_prompt(task)

        self.assertIn("Authorization: Token agent-token-123", prompt)
        self.assertIn("/api/v1/chat/messages/", prompt)

    def test_prompt_omits_chat_token_when_access_is_disabled(self):
        self.agent.chat_api_token = "stale-token"
        self.agent.save(update_fields=("chat_api_token",))
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Disabled API token",
        )

        prompt = _build_workflow_task_prompt(task)

        self.assertNotIn("Authorization: Token", prompt)

    def test_prompt_omits_chat_token_when_not_issued(self):
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="No token prompt",
        )

        prompt = _build_workflow_task_prompt(task)

        self.assertNotIn("Authorization: Token", prompt)

    @staticmethod
    def _enqueue(**kwargs):
        return kwargs["celery_task_id"]

    def _dispatch(self):
        with patch(
            "workflows.orchestration.enqueue_dsh_task_execution",
            side_effect=self._enqueue,
        ):
            return dispatch_ready_workflow_tasks()

    def test_task_without_dependencies_is_dispatched(self):
        task = create_workflow_task(
            project=self.project,
            agent=self.agent,
            title="Implement feature",
            description="Build it.",
        )

        self.assertEqual(self._dispatch(), 1)
        task.refresh_from_db()
        self.assertEqual(task.celery_task_id, f"workflow-task-{task.pk}")
        self.assertTrue(task.prompt)
        self.assertIn("Implement feature", task.prompt)

    def test_task_waits_for_dependency_success(self):
        other_agent = AgentProfile.objects.create(
            slug="task-reviewer",
            name="Task Reviewer",
            initials="TR",
            role="Reviewer",
            is_hired=True,
        )
        self.project.team_members.add(other_agent)
        dependency = create_workflow_task(
            project=self.project, agent=self.agent, title="Foundation"
        )
        dependent = create_workflow_task(
            project=self.project,
            agent=other_agent,
            title="On top",
            dependencies=[dependency],
        )

        self.assertEqual(self._dispatch(), 1)
        dependent.refresh_from_db()
        self.assertEqual(dependent.celery_task_id, "")

        dependency.status = WorkflowTask.Status.SUCCEEDED
        dependency.save(update_fields=("status",))
        self.assertEqual(self._dispatch(), 1)
        dependent.refresh_from_db()
        self.assertEqual(dependent.celery_task_id, f"workflow-task-{dependent.pk}")

    def test_task_with_unhired_agent_is_marked_failed(self):
        self.agent.is_hired = False
        self.agent.save(update_fields=("is_hired",))
        task = create_workflow_task(project=self.project, agent=self.agent, title="Doomed")

        self.assertEqual(self._dispatch(), 0)
        task.refresh_from_db()
        self.assertEqual(task.status, WorkflowTask.Status.FAILED)
        self.assertTrue(WorkflowEvent.objects.filter(task=task).exists())

    def test_task_prompt_describes_github_access_when_credentials_stored(self):
        self.project.repository_url = "https://github.com/ogsvnv/agent-forge"
        self.project.github_token = "ghp_test_token"
        self.project.save(update_fields=("repository_url", "github_token"))

        task = create_workflow_task(project=self.project, agent=self.agent, title="Use GitHub")
        self._dispatch()
        task.refresh_from_db()

        self.assertIn("ДОСТУП К GITHUB", task.prompt)
        self.assertIn('GH_CONFIG_DIR="$DSH_HOME/.gh-config"', task.prompt)
        self.assertNotIn("ghp_test_token", task.prompt)

    def test_task_prompt_describes_github_access_without_repository_url(self):
        self.project.github_token = "ghp_test_token"
        self.project.save(update_fields=("github_token",))

        task = create_workflow_task(project=self.project, agent=self.agent, title="Use GitHub")
        self._dispatch()
        task.refresh_from_db()

        self.assertIn("ДОСТУП К GITHUB", task.prompt)
        self.assertIn('GH_CONFIG_DIR="$DSH_HOME/.gh-config"', task.prompt)
        self.assertNotIn("ghp_test_token", task.prompt)

    def test_task_prompt_omits_github_access_without_credentials(self):
        self.project.repository_url = "https://github.com/ogsvnv/agent-forge"
        self.project.save(update_fields=("repository_url",))

        task = create_workflow_task(project=self.project, agent=self.agent, title="No creds")
        self._dispatch()
        task.refresh_from_db()

        self.assertNotIn("ДОСТУП К GITHUB", task.prompt)
