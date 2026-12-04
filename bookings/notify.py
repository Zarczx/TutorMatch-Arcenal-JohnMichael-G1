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


def detail(b):
    return reverse("booking_detail", args=[b.pk])


def booking_cancelled(b, was_pending=False):
    """Pending requests withdrawn by the student, or confirmed sessions cancelled in good time by either side."""
    by = b.cancelled_by or b.student
    other = b.other_party(by)
    verb = "withdrew the request for" if was_pending else "cancelled"
    reason = f" Reason: {b.cancel_reason}" if b.cancel_reason else ""
    notify(other, "Session cancelled", f"{by.full_name} {verb} the {b.subject.name} session on {when(b)}.{reason}"[:255],
           b, detail(b))


def late_cancellation(b):
    by = b.cancelled_by
    notify(b.other_party(by), "Late cancellation: session is off",
           f"{by.full_name} can’t make the {b.subject.name} session on {when(b)}. Reason: {b.cancel_reason}"[:255],
           b, detail(b))


def reschedule_proposed(r):
    b = r.booking
    notify(b.other_party(r.proposed_by), "New time proposed",
           f"{r.proposed_by.full_name} asked to move {b.subject.name} from {when(b)} to "
           f"{r.date:%a, %b} {r.date.day} at {r.start_time.strftime('%I:%M %p').lstrip('0')}. Accept or decline it."[:255],
           b, detail(b))


def reschedule_answered(r):
    b = r.booking
    verb = "accepted" if r.status == r.Status.ACCEPTED else "declined"
    notify(r.proposed_by, f"New time {verb}",
           f"{b.other_party(r.proposed_by).full_name} {verb} the new time for {b.subject.name}."
           + (f" It’s now {when(b)}." if verb == "accepted" else " The original time stands."), b, detail(b))


REPORT_STATUS_TEXT = {
    "received": "We received your report and will look into it.",
    "under_review": "A staff member is reviewing your report.",
    "resolved": "Your report has been resolved. Thank you for letting us know.",
}


def report_status(report):
    notify(report.reporter, f"Report {report.get_status_display().lower()}",
           f"{report.get_reason_display()}: {REPORT_STATUS_TEXT[report.status]}", report.booking,
           reverse("report_detail", args=[report.pk]))


def no_show_reported(report):
    b = report.booking
    notify(report.reported_user, "Please respond: missed session reported",
           f"{report.reporter.full_name} reported that you didn’t show up for {b.subject.name} on {when(b)}. "
           "Confirm or dispute it within 48 hours.", b, reverse("report_detail", args=[report.pk]))


def no_show_answered(report):
    verb = "confirmed" if report.response == "confirmed" else "disputed"
    notify(report.reporter, f"No-show report {verb}",
           f"{report.reported_user.full_name} {verb} your report."
           + (" Staff will review it." if verb == "disputed" else ""), report.booking,
           reverse("report_detail", args=[report.pk]))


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
