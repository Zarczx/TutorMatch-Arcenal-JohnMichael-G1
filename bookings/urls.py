from django.urls import path

from . import views

urlpatterns = [
    path("bookings/", views.booking_list, name="booking_list"),
    path("bookings/new/<int:tutor_id>/", views.booking_create, name="booking_create"),
    path("bookings/<int:pk>/edit/", views.booking_update, name="booking_update"),
    path("bookings/<int:pk>/", views.booking_detail, name="booking_detail"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("bookings/<int:pk>/cant-make-it/", views.booking_late_cancel, name="booking_late_cancel"),
    path("bookings/<int:pk>/new-time/", views.reschedule_create, name="reschedule_create"),
    path("new-time/<int:pk>/", views.reschedule_respond, name="reschedule_respond"),
    path("bookings/<int:pk>/report/", views.report_create, name="report_create"),
    path("reports/<int:pk>/", views.report_detail, name="report_detail"),
    path("reports/<int:pk>/respond/", views.report_respond, name="report_respond"),
    path("reports/<int:pk>/screenshot/", views.report_file, name="report_file"),
    path("bookings/<int:pk>/delete/", views.booking_delete, name="booking_delete"),
    path("bookings/<int:pk>/respond/", views.booking_respond, name="booking_respond"),
    path("bookings/<int:pk>/complete/", views.booking_complete, name="booking_complete"),
    path("bookings/<int:pk>/log/", views.session_log, name="session_log"),
    path("bookings/<int:pk>/review/", views.review_create, name="review_create"),
    path("progress/", views.progress, name="progress"),
    path("notifications/", views.notification_list, name="notifications"),
    path("notifications/read-all/", views.notification_read_all, name="notifications_read_all"),
    path("notifications/<int:pk>/", views.notification_open, name="notification_open"),
]
