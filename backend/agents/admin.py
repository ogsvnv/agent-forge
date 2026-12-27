"""Admin configuration for AI employee profiles."""

from django.contrib import admin

from agents.models import AgentProfile


@admin.register(AgentProfile)
class AgentProfileAdmin(admin.ModelAdmin):
    """Manage the company roster and office desk assignments."""

    list_display = ("name", "role", "slug", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "role", "slug")
