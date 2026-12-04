from django.contrib import admin

from .models import Block, Conversation


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """Metadata only. Staff read a conversation from its report, where the access is logged."""
    list_display = ("student", "tutor", "created_at", "last_message_at")
    search_fields = ("student__username", "tutor__username")
    readonly_fields = ("student", "tutor", "created_at", "last_message_at", "student_read_at", "tutor_read_at")

    def has_add_permission(self, request):
        return False


@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ("blocker", "blocked", "created_at")
    search_fields = ("blocker__username", "blocked__username")
