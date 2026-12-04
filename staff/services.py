"""Staff actions. Each one changes the data, writes the audit log and tells the people affected."""
from datetime import timedelta

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings import notify as notes
from bookings.models import Booking, Report
from bookings.policy import check_strikes
from core.models import SiteSettings
from directory.models import Subject

from .models import StaffAction

K = StaffAction.Kind
TS = User.TutorStatus


def log(actor, kind, note="", **targets):
    return StaffAction.objects.create(actor=actor, kind=kind, note=note, **targets)


# ---------- Tutor approval ----------
TUTOR_MESSAGES = {
    TS.APPROVED: ("Your tutor profile is approved", "You now have a Verified badge, and students can find and book you."),
    TS.CHANGES: ("Changes requested on your tutor profile", "Staff asked for changes: {note} Update your profile and send it again."),
    TS.REJECTED: ("Your tutor application was not approved", "Reason: {note}"),
    TS.REVOKED: ("Your tutor approval was revoked", "Reason: {note} Students can’t book you until it is approved again."),
}
TUTOR_KINDS = {TS.APPROVED: K.TUTOR_APPROVED, TS.CHANGES: K.TUTOR_CHANGES, TS.REJECTED: K.TUTOR_REJECTED,
               TS.REVOKED: K.TUTOR_REVOKED}


@transaction.atomic
def set_tutor_status(actor, tutor, status, note=""):
    tutor.tutor_status = status
    tutor.tutor_status_reason = "" if status == TS.APPROVED else note
    tutor.tutor_reviewed_at = timezone.now()
    tutor.save(update_fields=["tutor_status", "tutor_status_reason", "tutor_reviewed_at"])
    log(actor, TUTOR_KINDS[status], note, target_user=tutor)
    title, body = TUTOR_MESSAGES[status]
    notes.notify(tutor, title, body.format(note=note.rstrip(".") + ".")[:255], link=reverse("tutor_verification"))


# ---------- Users ----------
@transaction.atomic
def warn_user(actor, user, note, report=None):
    log(actor, K.USER_WARNED, note, target_user=user, report=report)
    notes.notify(user, "A warning from TutorMatch staff", note[:255], link=reverse("notifications"))


@transaction.atomic
def suspend_user(actor, user, days, note, report=None):
    user.suspended_until = timezone.now() + timedelta(days=days)
    user.restriction_reason = note
    user.save(update_fields=["suspended_until", "restriction_reason"])
    log(actor, K.USER_SUSPENDED, f"{days} day{'s' if days != 1 else ''}: {note}", target_user=user, report=report)
    notes.notify(user, f"Your account is suspended for {days} day{'s' if days != 1 else ''}", note[:255],
                 link=reverse("account_restricted"))


@transaction.atomic
def ban_user(actor, user, note, report=None):
    user.is_banned, user.restriction_reason = True, note
    user.save(update_fields=["is_banned", "restriction_reason"])
    log(actor, K.USER_BANNED, note, target_user=user, report=report)
    notes.notify(user, "Your account has been banned", note[:255], link=reverse("account_restricted"))


@transaction.atomic
def reinstate_user(actor, user, note):
    user.is_banned, user.suspended_until, user.restriction_reason = False, None, ""
    user.save(update_fields=["is_banned", "suspended_until", "restriction_reason"])
    log(actor, K.USER_REINSTATED, note, target_user=user)
    notes.notify(user, "Your account is active again", note[:255], link=reverse("dashboard"))


@transaction.atomic
def clear_flag(actor, user, note):
    user.flagged_at, user.flag_reason = None, ""
    user.save(update_fields=["flagged_at", "flag_reason"])
    log(actor, K.FLAG_CLEARED, note, target_user=user)


# ---------- Reports ----------
def _set_report_status(report, status, resolution=""):
    report.status = status
    if status == Report.Status.RESOLVED:
        report.resolution, report.resolved_at = resolution, timezone.now()
    report.save(update_fields=["status", "resolution", "resolved_at", "updated_at"])
    notes.report_status(report)


@transaction.atomic
def start_review(actor, report):
    if report.status == Report.Status.RECEIVED:
        _set_report_status(report, Report.Status.UNDER_REVIEW)
        log(actor, K.REPORT_REVIEW, "", report=report, target_user=report.reported_user)


@transaction.atomic
def resolve_report(actor, report, action, note, days=None, confirm_no_show=False):
    """action is dismiss, warn, suspend or ban. The reported user is the one acted on."""
    user = report.reported_user
    if confirm_no_show and report.is_no_show and not report.no_show_confirmed:
        report.no_show_confirmed = True
        report.save(update_fields=["no_show_confirmed"])
        log(actor, K.NO_SHOW_CONFIRMED, note, report=report, target_user=user)
        check_strikes(user)
    if action == "dismiss":
        log(actor, K.REPORT_DISMISSED, note, report=report, target_user=user)
    elif action == "warn":
        warn_user(actor, user, note, report)
    elif action == "suspend":
        suspend_user(actor, user, days, note, report)
    elif action == "ban":
        ban_user(actor, user, note, report)
    _set_report_status(report, Report.Status.RESOLVED, {"dismiss": "dismissed", "warn": "warned",
                                                        "suspend": "suspended", "ban": "banned"}[action])


# ---------- Subjects ----------
@transaction.atomic
def merge_subjects(actor, source, target):
    """Move every tutor link and booking from `source` to `target`, then remove `source`."""
    moved_tutors = list(source.tutors.all())
    target.tutors.add(*moved_tutors)
    moved_bookings = Booking.objects.filter(subject=source).update(subject=target)
    note = f"Merged “{source.name}” into “{target.name}”: {len(moved_tutors)} tutor link(s), {moved_bookings} booking(s) moved."
    log(actor, K.SUBJECT_MERGED, note, subject=target)
    source.delete()
    return note


# ---------- Settings ----------
@transaction.atomic
def save_settings(actor, site, changed):
    site.updated_by = actor
    site.save()
    log(actor, K.SETTINGS_CHANGED, ", ".join(changed))
    return flag_rates_over_max(site)


def flag_rates_over_max(site):
    """Tutors above a new maximum (or below a new minimum) are flagged and asked to update, never changed silently."""
    over = User.objects.filter(role=User.Role.TUTOR, hourly_rate__gt=site.max_hourly_rate)
    under = User.objects.filter(role=User.Role.TUTOR, hourly_rate__lt=site.min_hourly_rate)
    flagged = 0
    for tutor, text in [(t, f"above the new maximum of ₱{site.max_hourly_rate:,.0f}") for t in over] + \
                       [(t, f"below the new minimum of ₱{site.min_hourly_rate:,.0f}") for t in under]:
        reason = f"Hourly rate ₱{tutor.hourly_rate:,.0f} is {text}"
        if reason not in tutor.flag_reason:
            tutor.flagged_at = tutor.flagged_at or timezone.now()
            tutor.flag_reason = "; ".join(filter(None, [tutor.flag_reason, reason]))[:255]
            tutor.save(update_fields=["flagged_at", "flag_reason"])
            notes.notify(tutor, "Please update your hourly rate",
                         f"{reason}. Edit your profile to set a rate within the allowed range.", link=reverse("profile_edit"))
            flagged += 1
    return flagged


def settings_obj():
    return SiteSettings.load()


def subjects_with_counts():
    from django.db.models import Count
    return Subject.objects.annotate(n_tutors=Count("tutors", distinct=True), n_bookings=Count("bookings", distinct=True))
