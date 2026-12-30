"""Admin configuration for projects."""

from django.contrib import admin

from projects.models import Project, ProjectMemory, ProjectTask


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    """Manage projects and inspect their progress."""

    list_display = ("name", "status", "default_branch", "created_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("name", "description", "repository_url")
    readonly_fields = ("id", "created_at", "updated_at")
    filter_horizontal = ("team_members",)


@admin.register(ProjectTask)
class ProjectTaskAdmin(admin.ModelAdmin):
    """Manage company-wide tasks and their assignments."""

    list_display = ("title", "project", "position", "executor", "status", "updated_at")
    list_filter = ("status", "position", "project")
    search_fields = ("title", "description", "executor__name", "project__name")
    readonly_fields = ("created_at", "updated_at")



@admin.register(ProjectMemory)
class ProjectMemoryAdmin(admin.ModelAdmin):
    """Review and maintain project knowledge records."""

    list_display = ("title", "project", "kind", "status", "updated_at")
    list_filter = ("status", "kind", "project")
    search_fields = ("title", "content", "project__name")
    readonly_fields = ("created_at", "updated_at")
