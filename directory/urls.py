from django.urls import path

from . import views

urlpatterns = [
    path("tutors/", views.tutor_list, name="tutor_list"),
    path("tutors/<int:pk>/", views.tutor_detail, name="tutor_detail"),
    path("my-subjects/", views.my_subjects, name="my_subjects"),
    path("availability/", views.availability, name="availability"),
    path("availability/<int:pk>/delete/", views.availability_delete, name="availability_delete"),
]
