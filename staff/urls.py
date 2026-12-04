from django.urls import path

from . import views

app_name = "staff"
urlpatterns = [
    path("", views.overview, name="overview"),
    path("tutors/", views.tutors, name="tutors"),
    path("tutors/<int:pk>/", views.tutor_review, name="tutor"),
    path("subjects/", views.subjects, name="subjects"),
    path("settings/", views.site_settings, name="settings"),
    path("reports/", views.reports, name="reports"),
    path("reports/<int:pk>/", views.report_review, name="report"),
    path("reports/<int:pk>/chat/", views.report_chat, name="report_chat"),
    path("users/", views.users, name="users"),
    path("users/<int:pk>/", views.user_detail, name="user"),
    path("bookings/", views.bookings, name="bookings"),
    path("audit/", views.audit, name="audit"),
]
