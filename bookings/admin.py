from django.contrib import admin

from .models import Booking, Notification, Review, SessionLog


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("subject", "student", "tutor", "date", "start_time", "status")
    list_filter = ("status", "subject")
    search_fields = ("student__username", "tutor__username")


@admin.register(SessionLog)
class SessionLogAdmin(admin.ModelAdmin):
    list_display = ("booking", "understanding_before", "understanding_after", "logged_at")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("booking", "rating", "created_at")
    list_filter = ("rating",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "is_read", "created_at")
    list_filter = ("is_read",)
