from django.contrib import admin

from .models import Booking, Notification, Report, RescheduleRequest, Review, SessionLog


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("subject", "student", "tutor", "date", "start_time", "duration", "status", "is_late_cancellation")
    list_filter = ("status", "is_late_cancellation", "subject", "date")
    search_fields = ("student__username", "student__first_name", "student__last_name",
                     "tutor__username", "tutor__first_name", "tutor__last_name", "notes")
    date_hierarchy = "date"
    readonly_fields = ("created_at", "updated_at", "cancelled_at", "cancelled_by")
    raw_id_fields = ("student", "tutor")


@admin.register(RescheduleRequest)
class RescheduleRequestAdmin(admin.ModelAdmin):
    list_display = ("booking", "proposed_by", "old_date", "date", "start_time", "status", "created_at")
    list_filter = ("status",)
    readonly_fields = ("created_at", "responded_at")
    raw_id_fields = ("booking", "proposed_by")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("reason", "reporter", "reported_user", "booking", "status", "response", "no_show_confirmed", "created_at")
    list_filter = ("status", "reason", "response", "no_show_confirmed", "created_at")
    search_fields = ("reporter__username", "reported_user__username", "description")
    readonly_fields = ("created_at", "updated_at", "responded_at", "resolved_at", "response_due")
    raw_id_fields = ("reporter", "reported_user", "booking")


@admin.register(SessionLog)
class SessionLogAdmin(admin.ModelAdmin):
    list_display = ("booking", "understanding_before", "understanding_after", "logged_at")
    search_fields = ("booking__student__username", "booking__tutor__username", "topics_covered")
    readonly_fields = ("logged_at",)
    raw_id_fields = ("booking",)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("booking", "rating", "created_at")
    list_filter = ("rating", "created_at")
    search_fields = ("booking__tutor__username", "booking__student__username", "comment")
    readonly_fields = ("created_at",)
    raw_id_fields = ("booking",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("user__username", "title", "body")
    readonly_fields = ("created_at",)
    raw_id_fields = ("user", "booking")
