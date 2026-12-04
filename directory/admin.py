from django.contrib import admin

from .models import AvailabilitySlot, Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_archived")
    list_filter = ("is_archived",)
    search_fields = ("name", "code")
    filter_horizontal = ("tutors",)


@admin.register(AvailabilitySlot)
class AvailabilitySlotAdmin(admin.ModelAdmin):
    list_display = ("tutor", "day_of_week", "start_time", "end_time")
    list_filter = ("day_of_week",)
    search_fields = ("tutor__username", "tutor__first_name", "tutor__last_name")
    raw_id_fields = ("tutor",)
