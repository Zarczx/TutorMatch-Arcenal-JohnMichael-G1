from django.contrib import admin

from .models import AvailabilitySlot, Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    filter_horizontal = ("tutors",)


@admin.register(AvailabilitySlot)
class AvailabilitySlotAdmin(admin.ModelAdmin):
    list_display = ("tutor", "day_of_week", "start_time", "end_time")
    list_filter = ("day_of_week",)
