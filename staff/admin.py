from django.contrib import admin

from .models import StaffAction


@admin.register(StaffAction)
class StaffActionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "kind", "target_user", "report", "subject", "note")
    list_filter = ("kind", "created_at")
    search_fields = ("actor__username", "target_user__username", "note")
    readonly_fields = [f.name for f in StaffAction._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False  # the audit log is append-only
