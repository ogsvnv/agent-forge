"""Private JSON API endpoints used exclusively by the DSH Worker."""

import hmac
import json
from datetime import timedelta
from functools import wraps
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from projects.models import Project

from workflows.events import (
    WorkerLeaseLost,
    record_workflow_event,
    record_workflow_task_event,
)
from workflows.models import DshPromptLog, WorkflowEvent, WorkflowStep, WorkflowTask

MAX_REQUEST_BYTES = 1_048_576
MAX_WORKER_ID_LENGTH = 120
MAX_EVENT_MESSAGE_LENGTH = 2000
MAX_EVENT_ID_LENGTH = 255
MAX_SESSION_ID_LENGTH = 255
MAX_ATTEMPT_ID_LENGTH = 64
MAX_CLEANUP_BATCH_SIZE = 100
SUPPORTED_EVENT_TYPES = frozenset(
    {
        "dsh.started",
        "dsh.progress",
        "dsh.message",
        "dsh.tool_call",
        "dsh.tool_result",
        "dsh.assistant",
        "dsh.activity",
        "review.started",
        "approval.required",
        "step.waiting",
        "dsh.completed",
        "dsh.failed",
    }
)


def dsh_worker_required(view):
    """Authenticate a DSH Worker using a dedicated constant-time bearer token."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        expected_token = settings.DSH_WORKER_API_TOKEN
        if not expected_token:
            return JsonResponse(
                {"detail": "Внутренний API Worker не настроен."},
                status=503,
            )
        authorization = request.headers.get("Authorization", "")
        scheme, separator, supplied_token = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not supplied_token
            or not hmac.compare_digest(supplied_token, expected_token)
        ):
            return JsonResponse(
                {"detail": "Недействительные учётные данные Worker."},
                status=401,
            )
        return view(request, *args, **kwargs)

    return wrapped


def _read_json(request):
    if len(request.body) > MAX_REQUEST_BYTES:
        return None, JsonResponse(
            {"detail": "Размер JSON превышает допустимый предел."},
            status=413,
        )
    try:
        payload = json.loads(request.body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, JsonResponse({"detail": "Некорректный JSON."}, status=400)
    if not isinstance(payload, dict):
        return None, JsonResponse({"detail": "JSON должен содержать объект."}, status=400)
    if payload.get("schema_version") != "1.0":
        return None, JsonResponse(
            {"detail": "Неподдерживаемая версия JSON-контракта."},
            status=400,
        )
    return payload, None


def _validate_worker_id(payload):
    worker_id = payload.get("worker_id")
    if (
        not isinstance(worker_id, str)
        or not worker_id.strip()
        or len(worker_id) > MAX_WORKER_ID_LENGTH
    ):
        return None
    return worker_id


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_event(request, step_id):  # noqa: PLR0911
    """Accept a versioned DSH event and apply it through the workflow service."""
    payload, error = _read_json(request)
    if error:
        return error

    worker_id = _validate_worker_id(payload)
    event_type = payload.get("event_type")
    message = payload.get("message", "")
    event_id = payload.get("event_id")
    event_payload = payload.get("payload", {})
    if worker_id is None:
        return JsonResponse({"detail": "Поле worker_id обязательно."}, status=400)
    if not isinstance(event_type, str) or event_type not in SUPPORTED_EVENT_TYPES:
        return JsonResponse({"detail": "Неподдерживаемый тип события."}, status=400)
    if not isinstance(message, str) or len(message) > MAX_EVENT_MESSAGE_LENGTH:
        return JsonResponse(
            {"detail": "Поле message должно содержать не более 2000 символов."},
            status=400,
        )
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > MAX_EVENT_ID_LENGTH:
        return JsonResponse(
            {"detail": "Поле event_id обязательно и не должно превышать 255 символов."},
            status=400,
        )
    if not isinstance(event_payload, dict):
        return JsonResponse({"detail": "Поле payload должно быть JSON-объектом."}, status=400)

    try:
        event = record_workflow_event(
            step_id=step_id,
            source=WorkflowEvent.Source.DSH,
            event_type=event_type,
            message=message,
            payload=event_payload,
            external_id=event_id,
            expected_worker_id=worker_id,
            allow_worker_takeover=(event_type == "dsh.started"),
        )
    except WorkflowStep.DoesNotExist:
        return JsonResponse({"detail": "Этап workflow не найден."}, status=404)
    except WorkerLeaseLost as exc:
        return JsonResponse({"detail": str(exc), "code": exc.code}, status=409)

    step_status = WorkflowStep.objects.only("status").get(pk=step_id).status
    return JsonResponse(
        {
            "schema_version": "1.0",
            "event_id": str(event.pk),
            "step_status": step_status,
        }
    )


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_prompt(request, step_id):  # noqa: PLR0911
    """Persist the exact prompt before the worker submits it to DSH."""
    payload, error = _read_json(request)
    if error:
        return error

    worker_id = _validate_worker_id(payload)
    session_id = payload.get("session_id")
    attempt_id = payload.get("attempt_id")
    prompt_type = payload.get("prompt_type")
    prompt = payload.get("prompt")
    if worker_id is None:
        return JsonResponse({"detail": "Поле worker_id обязательно."}, status=400)
    if (
        not isinstance(session_id, str)
        or not session_id.strip()
        or len(session_id) > MAX_SESSION_ID_LENGTH
    ):
        return JsonResponse({"detail": "Некорректное поле session_id."}, status=400)
    if (
        not isinstance(attempt_id, str)
        or not attempt_id.strip()
        or len(attempt_id) > MAX_ATTEMPT_ID_LENGTH
    ):
        return JsonResponse({"detail": "Некорректное поле attempt_id."}, status=400)
    if prompt_type not in DshPromptLog.PromptType.values:
        return JsonResponse({"detail": "Некорректное поле prompt_type."}, status=400)
    if not isinstance(prompt, str) or not prompt.strip():
        return JsonResponse({"detail": "Поле prompt обязательно."}, status=400)

    with transaction.atomic():
        step = WorkflowStep.objects.select_for_update().filter(pk=step_id).first()
        if step is None:
            return JsonResponse({"detail": "Этап workflow не найден."}, status=404)
        active_statuses = (
            WorkflowStep.Status.RUNNING,
            WorkflowStep.Status.REVIEW,
            WorkflowStep.Status.WAITING,
        )
        if (
            step.worker_id != worker_id
            or step.status not in active_statuses
            or step.dsh_session_id != session_id
        ):
            return JsonResponse(
                {"detail": "Worker больше не владеет этой DSH-сессией.", "code": "lease_lost"},
                status=409,
            )

        prompt_log, created = DshPromptLog.objects.get_or_create(
            step=step,
            attempt_id=attempt_id,
            defaults={
                "session_id": session_id,
                "worker_id": worker_id,
                "prompt_type": prompt_type,
                "prompt": prompt,
            },
        )
        if not created and (
            prompt_log.session_id != session_id
            or prompt_log.worker_id != worker_id
            or prompt_log.prompt_type != prompt_type
            or prompt_log.prompt != prompt
        ):
            return JsonResponse(
                {"detail": "attempt_id уже использован для другого промпта."},
                status=409,
            )

    return JsonResponse(
        {
            "schema_version": "1.0",
            "prompt_id": str(prompt_log.pk),
            "created": created,
        }
    )


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_heartbeat(request, step_id):
    """Refresh heartbeat only while the caller still owns an active workflow step."""
    payload, error = _read_json(request)
    if error:
        return error
    worker_id = _validate_worker_id(payload)
    if worker_id is None:
        return JsonResponse({"detail": "Поле worker_id обязательно."}, status=400)

    with transaction.atomic():
        step = WorkflowStep.objects.select_for_update().filter(pk=step_id).first()
        if step is None:
            return JsonResponse({"detail": "Этап workflow не найден."}, status=404)
        active_statuses = (
            WorkflowStep.Status.RUNNING,
            WorkflowStep.Status.REVIEW,
            WorkflowStep.Status.WAITING,
        )
        if step.worker_id != worker_id or step.status not in active_statuses:
            return JsonResponse(
                {"detail": "Worker больше не владеет активным этапом."},
                status=409,
            )
        step.heartbeat_at = timezone.now()
        step.save(update_fields=("heartbeat_at",))

    return JsonResponse({"schema_version": "1.0", "ok": True})


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_task_event(request, task_id):  # noqa: PLR0911
    """Accept a versioned DSH event for a workflow task."""
    payload, error = _read_json(request)
    if error:
        return error

    worker_id = _validate_worker_id(payload)
    event_type = payload.get("event_type")
    message = payload.get("message", "")
    event_id = payload.get("event_id")
    event_payload = payload.get("payload", {})
    if worker_id is None:
        return JsonResponse({"detail": "Поле worker_id обязательно."}, status=400)
    if not isinstance(event_type, str) or event_type not in SUPPORTED_EVENT_TYPES:
        return JsonResponse({"detail": "Неподдерживаемый тип события."}, status=400)
    if not isinstance(message, str) or len(message) > MAX_EVENT_MESSAGE_LENGTH:
        return JsonResponse(
            {"detail": "Поле message должно содержать не более 2000 символов."},
            status=400,
        )
    if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > MAX_EVENT_ID_LENGTH:
        return JsonResponse(
            {"detail": "Поле event_id обязательно и не должно превышать 255 символов."},
            status=400,
        )
    if not isinstance(event_payload, dict):
        return JsonResponse({"detail": "Поле payload должно быть JSON-объектом."}, status=400)

    try:
        event = record_workflow_task_event(
            task_id=task_id,
            source=WorkflowEvent.Source.DSH,
            event_type=event_type,
            message=message,
            payload=event_payload,
            external_id=event_id,
            expected_worker_id=worker_id,
            allow_worker_takeover=(event_type == "dsh.started"),
        )
    except WorkflowTask.DoesNotExist:
        return JsonResponse({"detail": "Задача workflow не найдена."}, status=404)
    except WorkerLeaseLost as exc:
        return JsonResponse({"detail": str(exc), "code": exc.code}, status=409)

    task_status = WorkflowTask.objects.only("status").get(pk=task_id).status
    return JsonResponse(
        {
            "schema_version": "1.0",
            "event_id": str(event.pk),
            "task_status": task_status,
        }
    )


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_task_heartbeat(request, task_id):
    """Refresh heartbeat only while the caller still owns an active workflow task."""
    payload, error = _read_json(request)
    if error:
        return error
    worker_id = _validate_worker_id(payload)
    if worker_id is None:
        return JsonResponse({"detail": "Поле worker_id обязательно."}, status=400)

    with transaction.atomic():
        task = WorkflowTask.objects.select_for_update().filter(pk=task_id).first()
        if task is None:
            return JsonResponse({"detail": "Задача workflow не найдена."}, status=404)
        active_statuses = (
            WorkflowTask.Status.RUNNING,
            WorkflowTask.Status.REVIEW,
            WorkflowTask.Status.WAITING,
        )
        if task.worker_id != worker_id or task.status not in active_statuses:
            return JsonResponse(
                {"detail": "Worker больше не владеет активной задачей."},
                status=409,
            )
        task.heartbeat_at = timezone.now()
        task.save(update_fields=("heartbeat_at",))

    return JsonResponse({"schema_version": "1.0", "ok": True})


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_cleanup_candidates(request):
    """Return terminal workflow steps whose workspace retention has expired."""
    _, error = _read_json(request)
    if error:
        return error

    now = timezone.now()
    completed_cutoff = now - timedelta(days=settings.DSH_WORKSPACE_RETENTION_DAYS)
    cancelled_cutoff = now - timedelta(days=settings.DSH_CANCELLED_WORKSPACE_RETENTION_DAYS)
    candidates = (
        WorkflowStep.objects.filter(workspace_cleaned_at__isnull=True)
        .filter(
            Q(
                status__in=(
                    WorkflowStep.Status.SUCCEEDED,
                    WorkflowStep.Status.FAILED,
                ),
                finished_at__lte=completed_cutoff,
            )
            | Q(
                status=WorkflowStep.Status.CANCELLED,
                finished_at__lte=cancelled_cutoff,
            )
        )
        .order_by("finished_at")
        .values_list("pk", flat=True)[:MAX_CLEANUP_BATCH_SIZE]
    )
    task_candidates = (
        WorkflowTask.objects.filter(workspace_cleaned_at__isnull=True)
        .filter(
            Q(
                status__in=(
                    WorkflowTask.Status.SUCCEEDED,
                    WorkflowTask.Status.FAILED,
                ),
                finished_at__lte=completed_cutoff,
            )
            | Q(
                status=WorkflowTask.Status.CANCELLED,
                finished_at__lte=cancelled_cutoff,
            )
        )
        .order_by("finished_at")
        .values_list("pk", flat=True)[:MAX_CLEANUP_BATCH_SIZE]
    )
    return JsonResponse(
        {
            "schema_version": "1.0",
            "step_ids": [str(step_id) for step_id in candidates],
            "task_ids": [str(candidate) for candidate in task_candidates],
        }
    )


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_cleanup_complete(request):
    """Mark workspaces as cleaned after the worker confirms filesystem removal."""
    payload, error = _read_json(request)
    if error:
        return error

    raw_step_ids = payload.get("step_ids", [])
    raw_task_ids = payload.get("task_ids", [])
    if not isinstance(raw_step_ids, list) or not isinstance(raw_task_ids, list):
        return JsonResponse(
            {"detail": "step_ids и task_ids должны быть списками UUID."},
            status=400,
        )
    if not raw_step_ids and not raw_task_ids:
        return JsonResponse(
            {"detail": "Требуется хотя бы один из списков step_ids или task_ids."},
            status=400,
        )
    if (
        len(raw_step_ids) > MAX_CLEANUP_BATCH_SIZE
        or len(raw_task_ids) > MAX_CLEANUP_BATCH_SIZE
        or any(not isinstance(value, str) for value in raw_step_ids + raw_task_ids)
    ):
        return JsonResponse(
            {"detail": f"Каждый список должен содержать не более {MAX_CLEANUP_BATCH_SIZE} UUID."},
            status=400,
        )

    try:
        step_ids = [UUID(step_id) for step_id in raw_step_ids]
        task_ids = [UUID(task_id) for task_id in raw_task_ids]
    except ValueError:
        return JsonResponse({"detail": "Список содержит некорректный UUID."}, status=400)

    now = timezone.now()
    completed_cutoff = now - timedelta(days=settings.DSH_WORKSPACE_RETENTION_DAYS)
    cancelled_cutoff = now - timedelta(days=settings.DSH_CANCELLED_WORKSPACE_RETENTION_DAYS)
    eligible_steps = Q(
        status__in=(
            WorkflowStep.Status.SUCCEEDED,
            WorkflowStep.Status.FAILED,
        ),
        finished_at__lte=completed_cutoff,
    ) | Q(
        status=WorkflowStep.Status.CANCELLED,
        finished_at__lte=cancelled_cutoff,
    )
    updated = (
        WorkflowStep.objects.filter(
            pk__in=step_ids,
            workspace_cleaned_at__isnull=True,
        )
        .filter(eligible_steps)
        .update(workspace_cleaned_at=now, updated_at=now)
    )
    eligible_tasks = Q(
        status__in=(
            WorkflowTask.Status.SUCCEEDED,
            WorkflowTask.Status.FAILED,
        ),
        finished_at__lte=completed_cutoff,
    ) | Q(
        status=WorkflowTask.Status.CANCELLED,
        finished_at__lte=cancelled_cutoff,
    )
    updated_tasks = (
        WorkflowTask.objects.filter(
            pk__in=task_ids,
            workspace_cleaned_at__isnull=True,
        )
        .filter(eligible_tasks)
        .update(workspace_cleaned_at=now, updated_at=now)
    )

    return JsonResponse(
        {
            "schema_version": "1.0",
            "updated": updated,
            "updated_tasks": updated_tasks,
        }
    )


@csrf_exempt
@require_POST
@dsh_worker_required
def worker_project_credentials(request, project_id):
    """Hand the project's GitHub credentials to the worker for one execution."""
    payload, error = _read_json(request)
    if error:
        return error

    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return JsonResponse({"detail": "Проект не найден."}, status=404)

    return JsonResponse(
        {
            "schema_version": "1.0",
            "github_ssh_private_key": project.github_ssh_private_key,
            "github_token": project.github_token,
        }
    )
