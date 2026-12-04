from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class TutorMatchUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "email_verified", "is_staff", "date_joined")
    list_filter = ("role", "email_verified", "is_staff", "is_active")
    search_fields = ("username", "email", "pending_email", "first_name", "last_name")
    readonly_fields = ("last_login", "date_joined", "verify_sent_at")
    fieldsets = UserAdmin.fieldsets + (
        ("TutorMatch", {"fields": ("role", "phone", "bio", "photo", "hourly_rate", "year_level")}),
        ("Email verification", {"fields": ("email_verified", "pending_email", "verify_sent_at")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (("TutorMatch", {"fields": ("email", "role")}),)
