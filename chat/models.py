"""Student–tutor chat: one conversation per pair, opened by a confirmed booking."""
import uuid

from django.conf import settings
from django.core.validators import MaxLengthValidator
from django.db import models
from django.urls import reverse

from tutormatch.storage import private_storage

MAX_LENGTH = 2000


def chat_upload_to(instance, filename):
    return f"chat/{instance.conversation_id}/{uuid.uuid4().hex}.webp"


class Conversation(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_chats")
    tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tutor_chats")
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # When each side last opened the thread. Drives unread counts and "Seen".
    student_read_at = models.DateTimeField(null=True, blank=True)
    tutor_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "tutor"], name="one_chat_per_pair")]
        ordering = ["-last_message_at", "-created_at"]

    def __str__(self):
        return f"{self.student} and {self.tutor}"

    def get_absolute_url(self):
        return reverse("chat_thread", args=[self.pk])

    def is_party(self, user):
        return user.pk in (self.student_id, self.tutor_id)

    def other(self, user):
        return self.tutor if user.pk == self.student_id else self.student

    def read_at(self, user):
        return self.student_read_at if user.pk == self.student_id else self.tutor_read_at

    def read_field(self, user):
        return "student_read_at" if user.pk == self.student_id else "tutor_read_at"


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_messages")
    body = models.TextField(max_length=MAX_LENGTH, blank=True, validators=[MaxLengthValidator(MAX_LENGTH)])
    image = models.FileField(upload_to=chat_upload_to, storage=private_storage, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    emailed = models.BooleanField(default=False, help_text="The recipient got the 15-minute unread email for it.")

    class Meta:
        ordering = ["created_at", "pk"]
        indexes = [models.Index(fields=["conversation", "created_at"])]

    def __str__(self):
        return f"{self.sender}: {self.body[:40]}"

    @property
    def is_deleted(self):
        return self.deleted_at is not None


class Block(models.Model):
    """`blocker` no longer wants messages or bookings from `blocked`."""
    blocker = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="blocked_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["blocker", "blocked"], name="one_block_per_pair")]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"

    @classmethod
    def between(cls, a, b):
        return cls.objects.filter(models.Q(blocker=a, blocked=b) | models.Q(blocker=b, blocked=a))
