"""Cancellation policy and strikes. All times are Asia/Manila (settings.TIME_ZONE)."""
from datetime import timedelta

from django.utils import timezone

from core.models import SiteSettings


def window_hours():
    return SiteSettings.load().cancellation_window_hours


def window_note():
    h = window_hours()
    return f"Sessions can’t be cancelled less than {h} hour{'s' if h != 1 else ''} before they start."


def policy_line():
    h = window_hours()
    return (f"Free cancellation until {h} hour{'s' if h != 1 else ''} before the session. After that, use "
            "“Can’t make it?”, which tells the other person right away and counts as a late cancellation.")


def cutoff(booking):
    """The last moment a confirmed session can be cancelled freely."""
    return booking.starts_at - timedelta(hours=window_hours())


def can_cancel_freely(booking, now=None):
    """Confirmed sessions: until the window starts. Exactly at the cutoff is already inside the window."""
    now = now or timezone.now()
    return booking.status == booking.Status.CONFIRMED and now < cutoff(booking)


def in_late_window(booking, now=None):
    """Inside the window but before the session starts: only a late cancellation is possible."""
    now = now or timezone.now()
    return booking.status == booking.Status.CONFIRMED and cutoff(booking) <= now < booking.starts_at


def can_report(booking, user, now=None):
    now = now or timezone.now()
    return (booking.is_party(user) and now >= booking.starts_at
            and booking.status in (booking.Status.CONFIRMED, booking.Status.COMPLETED, booking.Status.CANCELLED))


def strike_counts(user, now=None):
    from .models import Booking, Report
    s = SiteSettings.load()
    since = (now or timezone.now()) - timedelta(days=s.strike_window_days)
    late = Booking.objects.filter(cancelled_by=user, is_late_cancellation=True, cancelled_at__gte=since).count()
    no_shows = Report.objects.filter(reported_user=user, no_show_confirmed=True, created_at__gte=since).count()
    return {"late": late, "no_shows": no_shows, "threshold": s.strike_threshold, "days": s.strike_window_days}


def check_strikes(user):
    """Flag the user for staff review once late cancellations or confirmed no-shows reach the threshold."""
    c = strike_counts(user)
    reasons = []
    if c["late"] >= c["threshold"]:
        reasons.append(f"{c['late']} late cancellations in {c['days']} days")
    if c["no_shows"] >= c["threshold"]:
        reasons.append(f"{c['no_shows']} confirmed no-shows in {c['days']} days")
    if reasons and not user.flagged_at:
        user.flagged_at = timezone.now()
        user.flag_reason = "; ".join(reasons)
        user.save(update_fields=["flagged_at", "flag_reason"])
        return True
    return False
