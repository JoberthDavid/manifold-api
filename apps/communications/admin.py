from django.contrib import admin

from .models import EmailLog


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "recipient", "subject", "status", "error")
    list_filter = ("status", "created_at")
    search_fields = ("recipient", "subject", "error")
    readonly_fields = ("created_at", "recipient", "subject", "status", "error", "provider")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
