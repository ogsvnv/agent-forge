"""Project list, creation, and detail API."""

import json
from http import HTTPStatus

from accounts.decorators import api_login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from workflows.orchestration import normalize_github_repository_url

from projects.models import Project

MAX_SSH_PRIVATE_KEY_LENGTH = 8192
MAX_GITHUB_TOKEN_LENGTH = 255


def _serialize_project(project: Project) -> dict:
    """Public representation. GitHub credentials are write-only by design."""
    return {
        "id": str(project.pk),
        "name": project.name,
        "description": project.description,
        "repository_url": project.repository_url,
        "default_branch": project.default_branch,
        "status": project.status,
        "status_label": project.get_status_display(),
        "has_github_ssh_key": bool(project.github_ssh_private_key.strip()),
        "has_github_token": bool(project.github_token.strip()),
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }


def _read_json(request):
    try:
        payload = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _string_field(payload: dict, field: str, default: str = ""):
    """Return the stripped string value, or None when the type is wrong."""
    value = payload.get(field, default)
    if not isinstance(value, str):
        return None
    return value.strip()


def _validate_common_fields(fields: dict):
    """Validate shared fields; return an error detail string or None."""
    if "name" in fields and not fields["name"]:
        return "Укажите название проекта."
    if fields.get("repository_url"):
        try:
            normalize_github_repository_url(fields["repository_url"])
        except ValueError as error:
            return str(error)
    for field, max_length in (
        ("name", 160),
        ("repository_url", 500),
        ("default_branch", 255),
        ("github_token", MAX_GITHUB_TOKEN_LENGTH),
    ):
        if field in fields and len(fields[field]) > max_length:
            return f"Поле {field} не должно превышать {max_length} символов."
    if (
        "github_ssh_private_key" in fields
        and len(fields["github_ssh_private_key"]) > MAX_SSH_PRIVATE_KEY_LENGTH
    ):
        return (
            f"Поле github_ssh_private_key не должно превышать "
            f"{MAX_SSH_PRIVATE_KEY_LENGTH} символов."
        )
    if "status" in fields and fields["status"] not in Project.Status.values:
        return "Недопустимый статус проекта."
    return None


def _read_credential_fields(payload: dict, fields: dict, required: bool) -> str | None:
    """Validate credential fields into `fields`; return an error detail or None.

    When `required` is False (PATCH), absent keys leave the stored value alone,
    while a present empty string clears it.
    """
    for field in ("github_ssh_private_key", "github_token"):
        if field not in payload:
            if required:
                fields[field] = ""
            continue
        value = payload[field]
        if not isinstance(value, str):
            return f"Поле {field} должно быть строкой."
        fields[field] = value.strip()
    return None


@api_login_required
@require_http_methods(["GET", "POST"])
def project_list(request):  # noqa: PLR0911
    """List projects or create one."""
    if request.method == "POST":
        payload = _read_json(request)
        if payload is None:
            return JsonResponse(
                {"detail": "Переданы некорректные данные."},
                status=HTTPStatus.BAD_REQUEST,
            )

        fields = {}
        for field, default in (
            ("name", ""),
            ("description", ""),
            ("repository_url", ""),
            ("default_branch", "main"),
        ):
            value = _string_field(payload, field, default)
            if value is None:
                return JsonResponse(
                    {"detail": f"Поле {field} должно быть строкой."},
                    status=HTTPStatus.BAD_REQUEST,
                )
            fields[field] = value
        error = _read_credential_fields(payload, fields, required=True)
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
        error = _validate_common_fields(fields)
        if error:
            return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

        project = Project.objects.create(
            name=fields["name"],
            description=fields["description"],
            repository_url=fields["repository_url"],
            default_branch=fields["default_branch"] or "main",
            github_ssh_private_key=fields["github_ssh_private_key"],
            github_token=fields["github_token"],
        )
        return JsonResponse(
            {"project": _serialize_project(project)},
            status=HTTPStatus.CREATED,
        )

    projects = Project.objects.all()
    return JsonResponse({"projects": [_serialize_project(project) for project in projects]})


@api_login_required
@require_http_methods(["GET", "PATCH"])
def project_detail(request, project_id):
    """Return one project or apply a partial update."""
    project = get_object_or_404(Project.objects.all(), pk=project_id)
    if request.method == "GET":
        return JsonResponse({"project": _serialize_project(project)})

    payload = _read_json(request)
    if payload is None:
        return JsonResponse(
            {"detail": "Переданы некорректные данные."},
            status=HTTPStatus.BAD_REQUEST,
        )

    fields = {}
    for field in ("name", "description", "repository_url", "default_branch", "status"):
        if field not in payload:
            continue
        value = _string_field(payload, field)
        if value is None:
            return JsonResponse(
                {"detail": f"Поле {field} должно быть строкой."},
                status=HTTPStatus.BAD_REQUEST,
            )
        fields[field] = value
    error = _read_credential_fields(payload, fields, required=False)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)
    error = _validate_common_fields(fields)
    if error:
        return JsonResponse({"detail": error}, status=HTTPStatus.BAD_REQUEST)

    for field, value in fields.items():
        setattr(project, field, value)
    if fields.get("default_branch") == "":
        project.default_branch = "main"
    project.save()
    return JsonResponse({"project": _serialize_project(project)})
