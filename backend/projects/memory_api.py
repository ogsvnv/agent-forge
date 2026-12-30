"""Project-scoped knowledge API with draft approval and ownership rules."""

import json
from http import HTTPStatus

from accounts.decorators import api_chat_authorization_required
from agents.models import AgentProfile
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from projects.models import Project, ProjectMemory

MAX_MEMORY_TITLE_LENGTH = 180
MAX_MEMORY_CONTENT_LENGTH = 20000
MAX_MEMORY_TAGS = 20
MAX_MEMORY_TAG_LENGTH = 40
MAX_MEMORY_QUERY_LENGTH = 200
DEFAULT_MEMORY_LIMIT = 100
MAX_MEMORY_LIMIT = 200


def _actor_profile(request) -> AgentProfile | None:
    try:
        return request.user.agent_profile
    except (AgentProfile.DoesNotExist, AttributeError):
        return None


def _memory_role(request) -> tuple[str, AgentProfile | None]:
    profile = _actor_profile(request)
    if request.user.is_superuser or (profile and profile.slug == "director"):
        return "director", profile
    if profile and (
        profile.slug == "project-manager"
        or (profile.position_id and profile.position.workflow_key == "project-manager")
    ):
        return "manager", profile
    return "contributor", profile


def _visible_memories(request, project: Project):
    """Hide other employees' drafts from non-managers."""
    queryset = ProjectMemory.objects.filter(project=project).select_related(
        "created_by_user",
        "created_by_agent",
        "updated_by_user",
        "updated_by_agent",
        "approved_by_user",
        "approved_by_agent",
    )
    role, profile = _memory_role(request)
    if role in {"director", "manager"}:
        return queryset

    visibility = Q(status=ProjectMemory.Status.APPROVED)
    ownership = Q()
    if request.user.is_authenticated:
        ownership |= Q(created_by_user=request.user)
    if profile:
        ownership |= Q(created_by_agent=profile)
    if ownership:
        visibility |= Q(status=ProjectMemory.Status.DRAFT) & ownership
    return queryset.filter(visibility)


def _project_access_error(request, project: Project):
    """Keep project knowledge private to its team, managers, and director."""
    role, profile = _memory_role(request)
    if role in {"director", "manager"}:
        return None
    if (
        profile
        and project.team_members.filter(
            pk=profile.pk,
            is_hired=True,
            is_active=True,
        ).exists()
    ):
        return None
    return JsonResponse({"detail": "Нет доступа к памяти этого проекта."}, status=403)


def _actor_name(user, agent) -> str | None:
    if agent:
        return agent.name
    if user:
        return user.get_full_name() or user.get_username()
    return None


def _serialize_memory(memory: ProjectMemory) -> dict:
    return {
        "id": memory.pk,
        "project_id": str(memory.project_id),
        "title": memory.title,
        "content": memory.content,
        "kind": memory.kind,
        "kind_label": memory.get_kind_display(),
        "tags": memory.tags,
        "status": memory.status,
        "status_label": memory.get_status_display(),
        "created_by": _actor_name(memory.created_by_user, memory.created_by_agent),
        "updated_by": _actor_name(memory.updated_by_user, memory.updated_by_agent),
        "approved_by": _actor_name(memory.approved_by_user, memory.approved_by_agent),
        "created_at": memory.created_at.isoformat(),
        "updated_at": memory.updated_at.isoformat(),
    }


def _read_json(request) -> dict | None:
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _parse_tags(value: object) -> list[str] | None:
    if not isinstance(value, list) or len(value) > MAX_MEMORY_TAGS:
        return None
    tags = []
    seen = set()
    for item in value:
        if not isinstance(item, str):
            return None
        tag = item.strip()
        if not tag or len(tag) > MAX_MEMORY_TAG_LENGTH:
            return None
        if tag.casefold() not in seen:
            tags.append(tag)
            seen.add(tag.casefold())
    return tags


def _parse_fields(  # noqa: PLR0911, PLR0912
    payload: dict, *, partial: bool
) -> tuple[dict | None, str | None]:
    allowed = {"title", "content", "kind", "tags", "status"}
    unknown = set(payload) - allowed
    if unknown:
        return None, f"Неизвестные поля: {', '.join(sorted(unknown))}."

    fields = {}
    for name, max_length in (
        ("title", MAX_MEMORY_TITLE_LENGTH),
        ("content", MAX_MEMORY_CONTENT_LENGTH),
    ):
        if name not in payload:
            if not partial:
                return None, "Укажите заголовок и содержание записи."
            continue
        value = payload[name]
        if not isinstance(value, str):
            return None, f"Поле {name} должно быть строкой."
        value = value.strip()
        if not value:
            return None, f"Поле {name} не должно быть пустым."
        if len(value) > max_length:
            return None, f"Поле {name} не должно превышать {max_length} символов."
        fields[name] = value

    if "kind" in payload:
        kind = payload["kind"]
        if not isinstance(kind, str) or kind not in ProjectMemory.Kind.values:
            return None, "Неизвестный тип записи."
        fields["kind"] = kind
    elif not partial:
        fields["kind"] = ProjectMemory.Kind.EXPERIENCE

    if "tags" in payload:
        tags = _parse_tags(payload["tags"])
        if tags is None:
            return None, "Теги должны быть списком строк (до 20 тегов по 40 символов)."
        fields["tags"] = tags
    elif not partial:
        fields["tags"] = []

    if "status" in payload:
        status = payload["status"]
        if not isinstance(status, str) or status not in ProjectMemory.Status.values:
            return None, "Неизвестный статус записи."
        fields["status"] = status

    return fields, None


def _actor_fields(request, prefix: str) -> dict:
    return {
        f"{prefix}_user": request.user,
        f"{prefix}_agent": _actor_profile(request),
    }


def _list_memories(request, project: Project, *, require_query: bool = False):
    queryset = _visible_memories(request, project)
    query = request.GET.get("q", "").strip()
    if require_query and not query:
        return JsonResponse({"detail": "Укажите поисковый запрос q."}, status=400)
    if len(query) > MAX_MEMORY_QUERY_LENGTH:
        return JsonResponse(
            {"detail": "Поисковый запрос не должен превышать 200 символов."}, status=400
        )
    if query:
        queryset = queryset.filter(Q(title__icontains=query) | Q(content__icontains=query))

    status = request.GET.get("status")
    if status:
        if status not in ProjectMemory.Status.values:
            return JsonResponse({"detail": "Неизвестный статус записи."}, status=400)
        queryset = queryset.filter(status=status)

    kind = request.GET.get("kind")
    if kind:
        if kind not in ProjectMemory.Kind.values:
            return JsonResponse({"detail": "Неизвестный тип записи."}, status=400)
        queryset = queryset.filter(kind=kind)

    try:
        limit = int(request.GET.get("limit", DEFAULT_MEMORY_LIMIT))
    except ValueError:
        limit = 0
    if not 1 <= limit <= MAX_MEMORY_LIMIT:
        return JsonResponse(
            {"detail": f"Параметр limit должен быть от 1 до {MAX_MEMORY_LIMIT}."}, status=400
        )

    memories = list(queryset[:limit])
    return JsonResponse(
        {"memories": [_serialize_memory(memory) for memory in memories], "count": len(memories)}
    )


@api_chat_authorization_required
@require_http_methods(["GET", "POST"])
def project_memory_list(request, project_id):  # noqa: PLR0911
    """List project knowledge or add a new draft/approved entry."""
    project = get_object_or_404(Project, pk=project_id)
    access_error = _project_access_error(request, project)
    if access_error:
        return access_error
    if request.method == "GET":
        return _list_memories(request, project)

    payload = _read_json(request)
    if payload is None:
        return JsonResponse({"detail": "Переданы некорректные данные."}, status=400)
    fields, error = _parse_fields(payload, partial=False)
    if error:
        return JsonResponse({"detail": error}, status=400)

    role, _ = _memory_role(request)
    status = fields.pop("status", ProjectMemory.Status.DRAFT)
    if status == ProjectMemory.Status.ARCHIVED:
        return JsonResponse({"detail": "Нельзя сразу создать архивную запись."}, status=400)
    if role == "contributor" and status != ProjectMemory.Status.DRAFT:
        return JsonResponse({"detail": "Сотрудник может создавать только черновики."}, status=403)

    actor = {**_actor_fields(request, "created_by"), **_actor_fields(request, "updated_by")}
    if status == ProjectMemory.Status.APPROVED:
        actor.update(_actor_fields(request, "approved_by"))
    memory = ProjectMemory.objects.create(project=project, status=status, **fields, **actor)
    return JsonResponse({"memory": _serialize_memory(memory)}, status=HTTPStatus.CREATED)


@api_chat_authorization_required
@require_http_methods(["GET"])
def project_memory_search(request, project_id):
    """Search visible project memory using case-insensitive text matching."""
    project = get_object_or_404(Project, pk=project_id)
    access_error = _project_access_error(request, project)
    if access_error:
        return access_error
    return _list_memories(request, project, require_query=True)


@api_chat_authorization_required
@require_http_methods(["GET", "PATCH", "DELETE"])
def project_memory_detail(request, project_id, memory_id):  # noqa: PLR0911
    """Read, update, or remove one visible project memory entry."""
    project = get_object_or_404(Project, pk=project_id)
    access_error = _project_access_error(request, project)
    if access_error:
        return access_error
    memory = get_object_or_404(_visible_memories(request, project), pk=memory_id)
    role, profile = _memory_role(request)

    if request.method == "GET":
        return JsonResponse({"memory": _serialize_memory(memory)})

    if request.method == "DELETE":
        if role != "director":
            return JsonResponse(
                {"detail": "Удалять записи памяти может только директор."}, status=403
            )
        memory.delete()
        return HttpResponse(status=HTTPStatus.NO_CONTENT)

    payload = _read_json(request)
    if payload is None or not payload:
        return JsonResponse({"detail": "Переданы некорректные данные."}, status=400)
    if role == "contributor" and (
        memory.status != ProjectMemory.Status.DRAFT
        or not (
            memory.created_by_user_id == request.user.pk
            or (profile and memory.created_by_agent_id == profile.pk)
        )
    ):
        return JsonResponse({"detail": "Изменять можно только собственные черновики."}, status=403)

    fields, error = _parse_fields(payload, partial=True)
    if error:
        return JsonResponse({"detail": error}, status=400)
    if role == "contributor" and "status" in fields:
        return JsonResponse(
            {"detail": "Изменять статус записи может только директор или менеджер."}, status=403
        )

    content_changed = bool(set(fields) & {"title", "content", "kind", "tags"})
    if (
        role in {"director", "manager"}
        and memory.status == ProjectMemory.Status.APPROVED
        and content_changed
        and fields.get("status") != ProjectMemory.Status.APPROVED
    ):
        fields["status"] = ProjectMemory.Status.DRAFT

    for name, value in fields.items():
        setattr(memory, name, value)
    memory.updated_by_user = request.user
    memory.updated_by_agent = profile
    if memory.status == ProjectMemory.Status.APPROVED:
        memory.approved_by_user = request.user
        memory.approved_by_agent = profile
    else:
        memory.approved_by_user = None
        memory.approved_by_agent = None
    memory.save()
    return JsonResponse({"memory": _serialize_memory(memory)})
