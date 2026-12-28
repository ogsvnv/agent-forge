"""Admin configuration for projects and their lifecycle stages."""

from django.contrib import admin

from projects.models import Project, ProjectStage, ProjectTask


class ProjectStageInline(admin.TabularInline):
    """Edit the eight ordered stages belonging to a project."""

    model = ProjectStage
    extra = 0
    can_delete = False
    fields = ("number", "title", "responsible_agent", "status", "last_message")
    ordering = ("number",)


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    """Manage projects and inspect their progress."""

    list_display = ("name", "status", "default_branch", "created_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("name", "description", "repository_url")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (ProjectStageInline,)


@admin.register(ProjectStage)
class ProjectStageAdmin(admin.ModelAdmin):
    """Inspect and update individual project stages."""

    list_display = ("project", "number", "title", "status", "responsible_agent", "updated_at")
    list_filter = ("status", "responsible_agent")
    search_fields = ("project__name", "title", "description", "last_message")
    readonly_fields = ("id", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False



@admin.register(ProjectTask)
class ProjectTaskAdmin(admin.ModelAdmin):
    """Manage company-wide tasks and their assignments."""

    list_display = ("title", "project", "position", "executor", "status", "updated_at")
    list_filter = ("status", "position", "project")
    search_fields = ("title", "description", "executor__name", "project__name")
    readonly_fields = ("created_at", "updated_at")
