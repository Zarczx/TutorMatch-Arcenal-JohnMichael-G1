from django.urls import path

from . import views

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/student/", views.student_dashboard, name="student_dashboard"),
    path("dashboard/tutor/", views.tutor_dashboard, name="tutor_dashboard"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("account-restricted/", views.account_restricted, name="account_restricted"),
    path("profile/verification/", views.tutor_verification, name="tutor_verification"),
    path("profile/verification/<int:pk>/delete/", views.proof_delete, name="proof_delete"),
    path("profile/verification/<int:pk>/file/", views.proof_file, name="proof_file"),
    path("verify-email/", views.verify_email, name="verify_email"),
    path("verify-email/resend/", views.verify_resend, name="verify_resend"),
    path("verify-email/change/", views.verify_change, name="verify_change"),
    path("verify-email/<str:token>/", views.verify_confirm, name="verify_confirm"),
]
