"""Admin configuration for AI employee profiles and their tasks."""

from django.contrib import admin

from agents.models import AgentPosition, AgentProfile, AgentTask


@admin.register(AgentPosition)
class AgentPositionAdmin(admin.ModelAdmin):
    """Manage reusable company positions and workflow mappings."""

    list_display = ("name", "workflow_key", "created_at")
    search_fields = ("name", "workflow_key")


@admin.register(AgentProfile)
class AgentProfileAdmin(admin.ModelAdmin):
    """Manage the company roster and employee instructions."""

    list_display = (
        "name",
        "role",
        "slug",
        "is_hired",
        "is_on_vacation",
        "director_enabled",
        "director_interval_minutes",
        "sort_order",
        "is_active",
    )
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_hired", "is_on_vacation", "director_enabled", "is_active")
    readonly_fields = ("director_last_run_at",)
    search_fields = ("name", "role", "slug", "duties", "instructions")


@admin.register(AgentTask)
class AgentTaskAdmin(admin.ModelAdmin):
    """Manage employee task records."""

    list_display = ("title", "agent", "status", "created_at", "updated_at")
    list_filter = ("status", "agent")
    search_fields = ("title", "description", "agent__name")
