"""Every chat rule lives here, so the views, the polling endpoints and the tests share one source of truth.

Transport is short polling (see static/js/chat.js). If the app moves to an ASGI server with Channels later,
only the views that call `updates()` need to change; these functions stay the same.
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, F, Max, Q
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking, Notification

from .models import Block, Conversation, Message

log = logging.getLogger(__name__)

WRITABLE_DAYS = 7           # a chat stays writable this long after the pair's last session ends
RATE_LIMIT = 20             # messages per user per minute
DELETE_MINUTES = 5          # senders can delete a message this long after sending it
EMAIL_AFTER_MINUTES = 15    # one email when a message is still unread after this long
OPENING = (Booking.Status.CONFIRMED, Booking.Status.COMPLETED)


class ChatError(Exception):
    """A rule stopped the action. The message is shown to the user as is."""


# ---------- Opening and access ----------
def open_for_booking(booking):
    """A confirmed (or completed) booking opens the pair's conversation. Returns it, or None."""
    if booking.status not in OPENING:
        return None
    conv, _ = Conversation.objects.get_or_create(student_id=booking.student_id, tutor_id=booking.tutor_id)
    return conv


def chats_for(user):
    """The user's conversations, newest activity first, with `unread` counted for this user."""
    mine = Q(student=user) | Q(tutor=user)
    theirs_unread = (Q(messages__deleted_at__isnull=True) & ~Q(messages__sender=user) & (
        (Q(student=user) & (Q(student_read_at__isnull=True) | Q(messages__created_at__gt=F("student_read_at")))) |
        (Q(tutor=user) & (Q(tutor_read_at__isnull=True) | Q(messages__created_at__gt=F("tutor_read_at"))))))
    return (Conversation.objects.filter(mine).select_related("student", "tutor")
            .annotate(unread=Count("messages", filter=theirs_unread), last_id=Max("messages__id"))
            .order_by(F("last_message_at").desc(nulls_last=True), "-created_at"))


def unread_total(user):
    if not user.is_authenticated:
        return 0
    base = Message.objects.filter(deleted_at__isnull=True).exclude(sender=user)
    as_student = base.filter(conversation__student=user).filter(
        Q(conversation__student_read_at__isnull=True) | Q(created_at__gt=F("conversation__student_read_at")))
    as_tutor = base.filter(conversation__tutor=user).filter(
        Q(conversation__tutor_read_at__isnull=True) | Q(created_at__gt=F("conversation__tutor_read_at")))
    return as_student.count() + as_tutor.count()


def last_session_end(conv):
    ends = [b.ends_at for b in Booking.objects.filter(student_id=conv.student_id, tutor_id=conv.tutor_id,
                                                         status__in=OPENING)]
    return max(ends) if ends else None


def writable(conv, user, now=None):
    """(True, "") when `user` may send, else (False, why) for the banner above the composer."""
    now = now or timezone.now()
    other = conv.other(user)
    if Block.objects.filter(blocker=user, blocked=other).exists():
        return False, f"You blocked {other.full_name}. Unblock them to send messages."
    if Block.objects.filter(blocker=other, blocked=user).exists():
        return False, "You can’t send messages in this conversation."
    if user.is_restricted or other.is_restricted:
        return False, "This conversation is closed because an account is not active."
    end = last_session_end(conv)
    if end is None:
        return False, "This conversation opens again when a session is confirmed."
    if now >= end + timedelta(days=WRITABLE_DAYS):
        return False, (f"This conversation became read-only {WRITABLE_DAYS} days after your last session. "
                       "It opens again when a new session is confirmed.")
    return True, ""


def closes_at(conv):
    end = last_session_end(conv)
    return end + timedelta(days=WRITABLE_DAYS) if end else None


# ---------- Messages ----------
def check_rate(user, now=None):
    now = now or timezone.now()
    recent = Message.objects.filter(sender=user, created_at__gte=now - timedelta(minutes=1)).count()
    if recent >= RATE_LIMIT:
        raise ChatError(f"You’re sending messages too fast. You can send {RATE_LIMIT} a minute. Wait a moment and try again.")


@transaction.atomic
def send(conv, user, body="", image=None):
    """Save a message after checking every rule. `image` must already be cleaned (see forms.MessageForm)."""
    ok, why = writable(conv, user)
    if not ok:
        raise ChatError(why)
    body = (body or "").strip()
    if not body and not image:
        raise ChatError("Write a message or attach an image.")
    check_rate(user)
    msg = Message(conversation=conv, sender=user, body=body)
    if image:
        msg.image.save(image.name, image, save=False)
    msg.save()
    Conversation.objects.filter(pk=conv.pk).update(last_message_at=msg.created_at,
                                                   **{conv.read_field(user): msg.created_at})
    _notify_in_app(conv, user, msg)
    return msg


def _notify_in_app(conv, sender, msg):
    """One unread in-app notification per conversation, refreshed with the latest message."""
    recipient, link = conv.other(sender), conv.get_absolute_url()
    preview = msg.body[:120] if msg.body else "Sent an image."
    title = f"New message from {sender.full_name}"[:120]
    updated = Notification.objects.filter(user=recipient, link=link, is_read=False).update(title=title, body=preview)
    if not updated:
        Notification.objects.create(user=recipient, title=title, body=preview, link=link)


def can_delete(msg, user, now=None):
    now = now or timezone.now()
    return msg.sender_id == user.pk and not msg.is_deleted and now - msg.created_at <= timedelta(minutes=DELETE_MINUTES)


def delete(msg, user):
    if msg.sender_id != user.pk:
        raise ChatError("You can only delete your own messages.")
    if msg.is_deleted:
        return msg
    if not can_delete(msg, user):
        raise ChatError(f"Messages can only be deleted within {DELETE_MINUTES} minutes of sending.")
    if msg.image:
        msg.image.delete(save=False)
    msg.body, msg.deleted_at = "", timezone.now()
    msg.save(update_fields=["body", "image", "deleted_at"])
    return msg


def mark_read(conv, user):
    now = timezone.now()
    Conversation.objects.filter(pk=conv.pk).update(**{conv.read_field(user): now})
    setattr(conv, conv.read_field(user), now)
    Notification.objects.filter(user=user, link=conv.get_absolute_url(), is_read=False).update(is_read=True)


def seen_id(conv, user):
    """The newest of `user`'s messages that the other side has seen, for the "Seen" label."""
    other_read = conv.tutor_read_at if user.pk == conv.student_id else conv.student_read_at
    if not other_read:
        return None
    return (conv.messages.filter(sender=user, created_at__lte=other_read, deleted_at__isnull=True)
            .order_by("-created_at", "-pk").values_list("pk", flat=True).first())


def updates(conv, user, after_id=0):
    """What the polling client needs: new messages, recent deletions and the Seen marker."""
    new = list(conv.messages.filter(pk__gt=after_id).select_related("sender"))
    recent_deletes = list(conv.messages.filter(pk__lte=after_id, deleted_at__gte=timezone.now() - timedelta(minutes=10))
                          .values_list("pk", flat=True))
    return new, recent_deletes


# ---------- Blocking ----------
def block(user, other):
    Block.objects.get_or_create(blocker=user, blocked=other)


def unblock(user, other):
    Block.objects.filter(blocker=user, blocked=other).delete()


def blocked_between(a, b):
    return Block.between(a, b).exists()


# ---------- Unread email ----------
def send_unread_emails(now=None):
    """Email each person once per conversation when a message has waited unread for 15 minutes.

    Every message older than 15 minutes is marked as handled, read or not, so nobody gets a second email for it.
    Runs from the polling endpoints (at most once a minute per worker) and from `manage.py send_chat_emails`.
    """
    now = now or timezone.now()
    cutoff = now - timedelta(minutes=EMAIL_AFTER_MINUTES)
    due = (Message.objects.filter(emailed=False, created_at__lte=cutoff, created_at__gte=now - timedelta(days=2))
           .select_related("conversation__student", "conversation__tutor", "sender"))
    groups = {}
    for m in due:
        conv = m.conversation
        recipient = conv.other(m.sender)
        read = conv.read_at(recipient)
        if m.is_deleted or (read and read >= m.created_at):
            continue
        groups.setdefault((conv.pk, recipient.pk), [conv, recipient, m.sender, 0])[3] += 1
    sent = 0
    for conv, recipient, sender, count in groups.values():
        if not recipient.email:
            continue
        noun = "message" if count == 1 else "messages"
        url = settings.SITE_URL.rstrip("/") + conv.get_absolute_url() if settings.SITE_URL else ""
        body = (f"Hi {recipient.first_name or recipient.username},\n\n"
                f"You have {count} unread {noun} from {sender.full_name} on TutorMatch."
                + (f"\n\nOpen the conversation: {url}" if url else "\n\nLog in to TutorMatch and open Messages to reply.")
                + "\n\nWe send at most one email per conversation for messages you haven’t read in 15 minutes.")
        try:
            send_mail(f"TutorMatch: {count} unread {noun} from {sender.full_name}", body,
                      settings.DEFAULT_FROM_EMAIL, [recipient.email])
            sent += 1
        except Exception:
            log.exception("Could not send chat email to user %s", recipient.pk)
    due.update(emailed=True)
    return sent


def maybe_send_unread_emails():
    """Cheap lazy trigger for hosts without a scheduler (Render free). At most once a minute per process."""
    if cache.add("chat:unread-email-run", 1, 60):
        try:
            send_unread_emails()
        except Exception:
            log.exception("Chat unread email run failed")
