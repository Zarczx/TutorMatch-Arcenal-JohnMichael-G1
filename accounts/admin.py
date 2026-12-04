from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import TutorProof, User


class TutorProofInline(admin.TabularInline):
    model = TutorProof
    extra = 0
    readonly_fields = ("original_name", "uploaded_at")
    fields = ("original_name", "file", "uploaded_at")


@admin.register(User)
class TutorMatchUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "tutor_status", "email_verified",
                    "is_banned", "flagged_at", "is_staff", "date_joined")
    list_filter = ("role", "tutor_status", "email_verified", "is_banned", "is_staff", "is_active")
    inlines = [TutorProofInline]
    search_fields = ("username", "email", "pending_email", "first_name", "last_name")
    readonly_fields = ("last_login", "date_joined", "verify_sent_at", "tutor_submitted_at", "tutor_reviewed_at")
    fieldsets = UserAdmin.fieldsets + (
        ("TutorMatch", {"fields": ("role", "phone", "bio", "photo", "hourly_rate", "year_level")}),
        ("Email verification", {"fields": ("email_verified", "pending_email", "verify_sent_at")}),
        ("Tutor approval", {"fields": ("tutor_status", "tutor_status_reason", "tutor_submitted_at", "tutor_reviewed_at")}),
        ("Restrictions", {"fields": ("suspended_until", "is_banned", "restriction_reason", "flagged_at", "flag_reason")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (("TutorMatch", {"fields": ("email", "role")}),)
