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
        "api_access_enabled",
        "is_hired",
        "is_on_vacation",
        "sort_order",
        "is_active",
    )
    list_editable = ("sort_order", "is_active")
    readonly_fields = ("api_access_enabled",)
    list_filter = ("api_access_enabled", "is_hired", "is_on_vacation", "is_active")
    search_fields = ("name", "role", "slug", "duties", "instructions")


@admin.register(AgentTask)
class AgentTaskAdmin(admin.ModelAdmin):
    """Manage employee task records."""

    list_display = ("title", "agent", "status", "created_at", "updated_at")
    list_filter = ("status", "agent")
    search_fields = ("title", "description", "agent__name")
