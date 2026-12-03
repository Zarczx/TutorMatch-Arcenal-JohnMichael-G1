"""Booking notifications: saved in the app and sent by email (SDD F-09)."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

from .models import Notification

log = logging.getLogger(__name__)


def notify(user, title, body="", booking=None, link=None):
    """Create an in-app notification for `user` and email them a copy."""
    link = link if link is not None else reverse("booking_list")
    note = Notification.objects.create(user=user, booking=booking, title=title, body=body, link=link)
    if user.email:
        try:
            send_mail(f"TutorMatch: {title}", f"{body}\n\nOpen TutorMatch to see the details.",
                      settings.DEFAULT_FROM_EMAIL, [user.email])
        except Exception:  # email trouble must never block a booking action
            log.exception("Could not send notification email to user %s", user.pk)
    return note


def when(b):
    return f"{b.date:%a, %b} {b.date.day} at {b.start_time.strftime('%I:%M %p').lstrip('0')}"


def booking_requested(b):
    notify(b.tutor, "New session request",
           f"{b.student.full_name} asked for {b.subject.name} on {when(b)}.", b)


def booking_answered(b):
    verb = "confirmed" if b.status == b.Status.CONFIRMED else "declined"
    notify(b.student, f"Session {verb}",
           f"{b.tutor.full_name} {verb} your {b.subject.name} session on {when(b)}.", b)


def booking_cancelled(b):
    notify(b.tutor, "Session cancelled",
           f"{b.student.full_name} cancelled the {b.subject.name} session on {when(b)}.", b)


def booking_completed(b):
    notify(b.student, "How was your session?",
           f"Your {b.subject.name} session with {b.tutor.full_name} is complete. Leave a rating to help other students.",
           b, reverse("review_create", args=[b.pk]))


def session_logged(b):
    log_ = b.log
    notify(b.student, "Your progress was logged",
           f"{b.tutor.full_name} logged your {b.subject.name} session: understanding "
           f"{log_.understanding_before} to {log_.understanding_after} out of 10.", b, reverse("progress"))


def review_received(b):
    notify(b.tutor, "You received a review",
           f"{b.student.full_name} rated your {b.subject.name} session {b.review.rating} out of 5.", b,
           reverse("tutor_detail", args=[b.tutor_id]))
