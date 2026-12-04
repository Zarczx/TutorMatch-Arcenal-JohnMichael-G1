from django.urls import path

from . import views

urlpatterns = [
    path("messages/", views.inbox, name="chat_inbox"),
    path("messages/unread/", views.unread, name="chat_unread"),
    path("messages/<int:pk>/", views.inbox, name="chat_thread"),
    path("messages/<int:pk>/poll/", views.poll, name="chat_poll"),
    path("messages/<int:pk>/send/", views.send, name="chat_send"),
    path("messages/<int:pk>/block/", views.block, name="chat_block"),
    path("messages/<int:pk>/report/", views.report, name="chat_report"),
    path("messages/m/<int:msg_pk>/delete/", views.delete, name="chat_delete"),
    path("messages/m/<int:msg_pk>/image/", views.image, name="chat_image"),
    path("messages/start/<int:booking_pk>/", views.start, name="chat_start"),
]
