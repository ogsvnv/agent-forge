"""Admin configuration for workflow execution records."""

from django.contrib import admin

from workflows.models import DshPromptLog, WorkflowEvent, WorkflowRun, WorkflowStep


class WorkflowStepInline(admin.TabularInline):
    """Edit the ordered employee steps belonging to a workflow run."""

    model = WorkflowStep
    extra = 0
    fields = ("sequence", "agent", "key", "title", "status")
    ordering = ("sequence",)


@admin.register(WorkflowRun)
class WorkflowRunAdmin(admin.ModelAdmin):
    """Manage workflow runs and their assigned steps."""

    list_display = ("title", "status", "created_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("title", "id")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (WorkflowStepInline,)


@admin.register(WorkflowStep)
class WorkflowStepAdmin(admin.ModelAdmin):
    """Inspect the execution state of each workflow step."""

    list_display = ("title", "agent", "run", "status", "sequence", "updated_at")
    list_filter = ("status", "agent")
    search_fields = ("title", "key", "run__title", "celery_task_id", "dsh_session_id")
    readonly_fields = ("id", "created_at", "updated_at", "started_at", "finished_at")


@admin.register(WorkflowEvent)
class WorkflowEventAdmin(admin.ModelAdmin):
    """Expose the immutable event journal for support and auditing."""

    list_display = ("created_at", "source", "event_type", "step")
    list_filter = ("source", "event_type")
    search_fields = ("message", "external_id", "step__title")
    readonly_fields = (
        "id",
        "step",
        "source",
        "event_type",
        "message",
        "payload",
        "external_id",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DshPromptLog)
class DshPromptLogAdmin(admin.ModelAdmin):
    """Expose the exact prompts submitted to DSH for support and auditing."""

    list_display = ("created_at", "step", "prompt_type", "session_id", "worker_id")
    list_filter = ("prompt_type", "created_at")
    search_fields = ("prompt", "step__title", "step__run__title", "session_id", "attempt_id")
    readonly_fields = (
        "id",
        "step",
        "session_id",
        "attempt_id",
        "worker_id",
        "prompt_type",
        "prompt",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
