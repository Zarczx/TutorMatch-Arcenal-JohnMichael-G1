from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from .views import landing

urlpatterns = [
    path("", landing, name="landing"),
    path("admin/", admin.site.urls),
    path("staff/", include("staff.urls")),
    path("", include("chat.urls")),
    path("", include("accounts.urls")),
    path("", include("directory.urls")),
    path("", include("bookings.urls")),
    # Uploaded profile photos. Django's static() helper only works with DEBUG on, so serve them directly.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

handler404 = "tutormatch.views.error_404"
handler500 = "tutormatch.views.error_500"
