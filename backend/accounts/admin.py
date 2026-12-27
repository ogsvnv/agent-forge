"""Admin configuration for account audit records."""

from django.contrib import admin

from accounts.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Expose the audit trail as read-only records in Django Admin."""

    list_display = ("created_at", "actor", "action", "target_type", "target_id", "message")
    list_filter = ("action", "created_at")
    search_fields = ("actor__username", "target_type", "target_id", "message", "ip_address")
    readonly_fields = tuple(field.name for field in AuditLog._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
