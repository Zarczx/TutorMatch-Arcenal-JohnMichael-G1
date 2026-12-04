from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User, bookable_tutors
from chat import services as chat_services
from tutormatch.files import serve_private

from . import notify, policy
from .forms import (BookingForm, CancelForm, LateCancelForm, ReportForm, ReportResponseForm, RescheduleForm,
                    ReviewForm, SessionLogForm)
from .models import Booking, Notification, Report, RescheduleRequest, overlapping
from .reports import student_progress

S = Booking.Status


@role_required("student")
def booking_create(request, tutor_id):
    """CREATE: a student requests a session with a tutor."""
    if request.user.needs_verification:  # also enforced by the account gate middleware
        return redirect("verify_email")
    tutor = get_object_or_404(bookable_tutors(), pk=tutor_id)
    if chat_services.blocked_between(request.user, tutor):
        messages.error(request, "You can’t book this tutor.")
        return redirect("tutor_list")
    if not tutor.teaches.filter(is_archived=False).exists():
        messages.error(request, "This tutor hasn’t listed any subjects yet.")
        return redirect("tutor_list")
    initial = {"subject": request.GET.get("subject")} if request.GET.get("subject", "").isdigit() else {}
    form = BookingForm(request.POST or None, tutor=tutor, student=request.user, initial=initial)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                booking = form.save(commit=False)
                booking.student, booking.tutor = request.user, tutor
                booking.save()
                notify.booking_requested(booking)
            messages.success(request, f"Request sent to {tutor.full_name}. You’ll see their reply here.")
            return redirect("booking_list")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "bookings/booking_form.html", {"form": form, "tutor": tutor, "heading": "Book a session",
                                                          "policy_line": policy.policy_line()})


@login_required
def booking_list(request):
    """READ: students see their requests; tutors see requests sent to them."""
    user = request.user
    if user.role == "tutor":
        qs = user.bookings_received.select_related("student", "subject", "log", "review")
    else:
        qs = user.bookings_made.select_related("tutor", "subject", "log", "review")
    status = request.GET.get("status", "")
    counts = {k: 0 for k in S.values}
    for value in qs.values_list("status", flat=True):
        counts[value] += 1
    if status in S.values:
        qs = qs.filter(status=status)
    return render(request, "bookings/booking_list.html", {
        "bookings": qs, "status": status, "total": sum(counts.values()),
        "statuses": [(v, label, counts[v]) for v, label in S.choices],
    })


@role_required("student")
def booking_update(request, pk):
    """UPDATE: a student edits a request that is still pending."""
    booking = get_object_or_404(Booking, pk=pk, student=request.user)
    if not booking.can_edit:
        messages.error(request, "Only pending requests can be edited.")
        return redirect("booking_list")
    form = BookingForm(request.POST or None, instance=booking, tutor=booking.tutor, student=request.user)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, "Booking updated.")
            return redirect("booking_list")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "bookings/booking_form.html",
                  {"form": form, "tutor": booking.tutor, "heading": "Edit booking", "booking": booking,
                   "policy_line": policy.policy_line()})


def party_booking(request, pk, lock=False):
    """A booking the current user is part of (student or tutor), or 404."""
    qs = Booking.objects.select_related("student", "tutor", "subject")
    if lock:
        qs = qs.select_for_update()
    return get_object_or_404(qs.filter(Q(student=request.user) | Q(tutor=request.user)), pk=pk)


@login_required
def booking_detail(request, pk):
    b = party_booking(request, pk)
    reschedule = b.reschedules.filter(status=RescheduleRequest.Status.PENDING).select_related("proposed_by").first()
    return render(request, "bookings/booking_detail.html", {
        "b": b, "other": b.other_party(request.user), "is_tutor": request.user.pk == b.tutor_id,
        "policy_line": policy.policy_line(), "window_note": policy.window_note(), "cutoff": policy.cutoff(b),
        "can_cancel_freely": policy.can_cancel_freely(b), "in_late_window": policy.in_late_window(b),
        "can_report": policy.can_report(b, request.user), "reschedule": reschedule,
        "reports": b.reports.filter(reporter=request.user),
        "cancel_form": CancelForm(),
    })


@login_required
@require_POST
def booking_cancel(request, pk):
    """Students withdraw pending requests; either side cancels a confirmed session outside the window."""
    with transaction.atomic():
        b = party_booking(request, pk, lock=True)
        form = CancelForm(request.POST)
        reason = form.cleaned_data["reason"].strip() if form.is_valid() else ""
        if b.status == S.PENDING and request.user.pk == b.student_id:
            was_pending = True
        elif b.status == S.CONFIRMED and policy.can_cancel_freely(b):
            was_pending = False
        elif policy.in_late_window(b):
            messages.error(request, policy.window_note() + " Use “Can’t make it?” instead.")
            return redirect("booking_detail", pk=b.pk)
        else:
            messages.error(request, "This booking can’t be cancelled.")
            return redirect("booking_detail", pk=b.pk)
        b.status, b.cancelled_by, b.cancelled_at, b.cancel_reason = S.CANCELLED, request.user, timezone.now(), reason
        b.save(update_fields=["status", "cancelled_by", "cancelled_at", "cancel_reason", "updated_at"])
        b.reschedules.filter(status=RescheduleRequest.Status.PENDING).update(status=RescheduleRequest.Status.WITHDRAWN)
        notify.booking_cancelled(b, was_pending)
    messages.success(request, "Request withdrawn." if was_pending else "Session cancelled. We let the other person know.")
    return redirect("booking_list")


@login_required
def booking_late_cancel(request, pk):
    """“Can’t make it?”: inside the window, record a late cancellation with a reason and tell the other side now."""
    b = party_booking(request, pk)
    if not policy.in_late_window(b):
        messages.error(request, "Late cancellation is only for confirmed sessions inside the cancellation window.")
        return redirect("booking_detail", pk=b.pk)
    form = LateCancelForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            b = party_booking(request, pk, lock=True)
            if not policy.in_late_window(b):
                messages.error(request, "This session can no longer be cancelled.")
                return redirect("booking_detail", pk=b.pk)
            b.status, b.cancelled_by, b.cancelled_at = S.CANCELLED, request.user, timezone.now()
            b.cancel_reason, b.is_late_cancellation = form.cleaned_data["reason"], True
            b.save(update_fields=["status", "cancelled_by", "cancelled_at", "cancel_reason", "is_late_cancellation",
                                  "updated_at"])
            b.reschedules.filter(status=RescheduleRequest.Status.PENDING).update(status=RescheduleRequest.Status.WITHDRAWN)
            notify.late_cancellation(b)
            policy.check_strikes(request.user)
        messages.success(request, f"Session cancelled. {b.other_party(request.user).full_name} has been told.")
        return redirect("booking_detail", pk=b.pk)
    return render(request, "bookings/late_cancel.html", {"b": b, "form": form, "window_note": policy.window_note(),
                                                          "counts": policy.strike_counts(request.user)})


@login_required
def reschedule_create(request, pk):
    """Propose a new time for a confirmed session. Same window as cancelling; the other side must accept."""
    b = party_booking(request, pk)
    if not policy.can_cancel_freely(b):
        messages.error(request, "Only confirmed sessions outside the cancellation window can be moved. " + policy.window_note())
        return redirect("booking_detail", pk=b.pk)
    if b.reschedules.filter(status=RescheduleRequest.Status.PENDING).exists():
        messages.error(request, "A new time is already waiting for a reply.")
        return redirect("booking_detail", pk=b.pk)
    form = RescheduleForm(request.POST or None, booking=b, initial={"date": b.date, "start_time": b.start_time})
    if request.method == "POST" and form.is_valid():
        r = RescheduleRequest.objects.create(booking=b, proposed_by=request.user, date=form.cleaned_data["date"],
                                             start_time=form.cleaned_data["start_time"], old_date=b.date,
                                             old_start_time=b.start_time)
        notify.reschedule_proposed(r)
        messages.success(request, f"New time sent to {b.other_party(request.user).full_name}. The session stays at the "
                                  "current time until they accept.")
        return redirect("booking_detail", pk=b.pk)
    return render(request, "bookings/reschedule_form.html", {"b": b, "form": form, "window_note": policy.window_note()})


@login_required
@require_POST
def reschedule_respond(request, pk):
    action = request.POST.get("action")
    with transaction.atomic():
        r = get_object_or_404(RescheduleRequest.objects.select_for_update().select_related("booking"), pk=pk,
                              status=RescheduleRequest.Status.PENDING)
        b = r.booking
        if not b.is_party(request.user):
            raise Http404
        if action == "withdraw" and request.user.pk == r.proposed_by_id:
            r.status, r.responded_at = r.Status.WITHDRAWN, timezone.now()
            r.save(update_fields=["status", "responded_at"])
            messages.success(request, "Proposal withdrawn.")
            return redirect("booking_detail", pk=b.pk)
        if request.user.pk == r.proposed_by_id or action not in ("accept", "decline"):
            raise PermissionDenied
        if action == "accept":
            form = RescheduleForm({"date": r.date, "start_time": r.start_time}, booking=b)
            if not policy.can_cancel_freely(b) or not form.is_valid():
                problem = "; ".join(e for errs in form.errors.values() for e in errs) if form.errors else policy.window_note()
                messages.error(request, f"This new time can’t be accepted any more: {problem}")
                return redirect("booking_detail", pk=b.pk)
            b.date, b.start_time = r.date, r.start_time
            b.save(update_fields=["date", "start_time", "updated_at"])
            r.status = r.Status.ACCEPTED
        else:
            r.status = r.Status.DECLINED
        r.responded_at = timezone.now()
        r.save(update_fields=["status", "responded_at"])
        notify.reschedule_answered(r)
    messages.success(request, "New time accepted." if r.status == r.Status.ACCEPTED else "New time declined.")
    return redirect("booking_detail", pk=b.pk)


@login_required
def report_create(request, pk):
    """Report a problem with a session, from its start time onward."""
    b = party_booking(request, pk)
    if not policy.can_report(b, request.user):
        messages.error(request, "You can report a problem once the session’s start time has passed.")
        return redirect("booking_detail", pk=b.pk)
    form = ReportForm(request.POST or None, request.FILES or None, reporter=request.user, booking=b)
    if request.method == "POST" and form.is_valid():
        if Report.objects.filter(reporter=request.user, booking=b, reason=form.cleaned_data["reason"]).exists():
            messages.error(request, "You already reported this problem for this session.")
            return redirect("booking_detail", pk=b.pk)
        with transaction.atomic():
            report = form.save(commit=False)
            report.reporter, report.reported_user, report.booking = request.user, b.other_party(request.user), b
            if report.is_no_show:
                report.response_due = timezone.now() + timedelta(hours=48)
            report.save()
            notify.report_status(report)
            if report.is_no_show:
                notify.no_show_reported(report)
        messages.success(request, "Thanks. Your report was sent to the TutorMatch team.")
        return redirect("report_detail", pk=report.pk)
    return render(request, "bookings/report_form.html", {"b": b, "form": form, "other": b.other_party(request.user)})


def visible_report(request, pk):
    report = get_object_or_404(Report.objects.select_related("reporter", "reported_user", "booking__subject"), pk=pk)
    if request.user.pk not in (report.reporter_id, report.reported_user_id) and not request.user.is_staff:
        raise Http404
    return report


@login_required
def report_detail(request, pk):
    report = visible_report(request, pk)
    is_reported = request.user.pk == report.reported_user_id
    form = ReportResponseForm() if is_reported and report.awaiting_response else None
    return render(request, "bookings/report_detail.html", {"r": report, "is_reported": is_reported, "form": form})


@login_required
@require_POST
def report_respond(request, pk):
    """The reported person confirms or disputes a no-show report within 48 hours."""
    with transaction.atomic():
        report = get_object_or_404(Report.objects.select_for_update(), pk=pk, reported_user=request.user)
        if not report.awaiting_response:
            messages.error(request, "This report can’t be answered any more.")
            return redirect("report_detail", pk=pk)
        form = ReportResponseForm(request.POST)
        if not form.is_valid():
            return render(request, "bookings/report_detail.html", {"r": report, "is_reported": True, "form": form})
        report.response, report.response_note = form.cleaned_data["answer"], form.cleaned_data["note"].strip()
        report.responded_at = timezone.now()
        if report.response == Report.Response.CONFIRMED:
            report.no_show_confirmed = True
            report.status, report.resolution, report.resolved_at = Report.Status.RESOLVED, "confirmed_by_user", timezone.now()
        report.save()
        notify.no_show_answered(report)
        if report.no_show_confirmed:
            notify.report_status(report)
            policy.check_strikes(report.reported_user)
    messages.success(request, "Thanks for your reply." if report.response == "disputed"
                     else "Thanks for confirming. It has been added to your record.")
    return redirect("report_detail", pk=pk)


@login_required
def report_file(request, pk):
    """The screenshot, only for the two people involved and staff."""
    return serve_private(visible_report(request, pk).screenshot)


@role_required("student")
def booking_delete(request, pk):
    """DELETE: a student removes a pending, declined, or cancelled booking (asks to confirm first)."""
    booking = get_object_or_404(Booking, pk=pk, student=request.user)
    if not booking.can_delete:
        messages.error(request, "Cancel this booking first, then you can delete it.")
        return redirect("booking_list")
    if request.method == "POST":
        booking.delete()
        messages.success(request, "Booking deleted.")
        return redirect("booking_list")
    return render(request, "bookings/booking_confirm_delete.html", {"booking": booking})


@role_required("tutor")
@require_POST
def booking_respond(request, pk):
    """A tutor confirms or declines a pending request sent to them."""
    action = request.POST.get("action")
    with transaction.atomic():
        booking = get_object_or_404(Booking.objects.select_for_update(), pk=pk, tutor=request.user)
        if booking.status != S.PENDING:
            messages.error(request, "This request has already been answered.")
        elif action == "confirm":
            if booking.start_dt < timezone.localtime().replace(tzinfo=None):
                messages.error(request, "This session time has already passed.")
            elif overlapping(Booking.objects.filter(tutor=request.user, status=S.CONFIRMED),
                             booking.date, booking.start_time, booking.duration, booking.pk):
                messages.error(request, "You already have a confirmed session at that time.")
            else:
                booking.status = S.CONFIRMED
                booking.save(update_fields=["status", "updated_at"])
                chat_services.open_for_booking(booking)
                notify.booking_answered(booking)
                messages.success(request, "Booking confirmed.")
        elif action == "decline":
            booking.status = S.DECLINED
            booking.save(update_fields=["status", "updated_at"])
            notify.booking_answered(booking)
            messages.success(request, "Booking declined.")
        else:
            messages.error(request, "Unknown action.")
    return redirect("booking_list")


@role_required("tutor")
@require_POST
def booking_complete(request, pk):
    booking = get_object_or_404(Booking, pk=pk, tutor=request.user)
    if booking.can_complete:
        booking.status = S.COMPLETED
        booking.save(update_fields=["status", "updated_at"])
        notify.booking_completed(booking)
        messages.success(request, "Session marked as completed. Log how it went while it’s fresh.")
        return redirect("session_log", pk=booking.pk)
    else:
        messages.error(request, "Only confirmed sessions that have started can be completed.")
    return redirect("booking_list")


@role_required("tutor")
def session_log(request, pk):
    """A tutor records topics and the student's understanding for a completed session (BR-14, BR-15)."""
    booking = get_object_or_404(Booking.objects.select_related("student", "subject"), pk=pk, tutor=request.user)
    if booking.status != S.COMPLETED:
        messages.error(request, "You can log a session only after it is completed.")
        return redirect("booking_list")
    if hasattr(booking, "log"):
        messages.error(request, "This session has already been logged.")
        return redirect("booking_list")
    form = SessionLogForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                entry = form.save(commit=False)
                entry.booking = booking
                entry.save()
                notify.session_logged(booking)
            messages.success(request, "Session logged. The student can now see their progress.")
            return redirect("booking_list")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "bookings/session_log_form.html", {"form": form, "booking": booking})


@role_required("student")
def review_create(request, pk):
    """A student rates a completed session once (BR-16, BR-17)."""
    booking = get_object_or_404(Booking.objects.select_related("tutor", "subject"), pk=pk, student=request.user)
    if booking.status != S.COMPLETED:
        messages.error(request, "You can review a session only after it is completed.")
        return redirect("booking_list")
    if hasattr(booking, "review"):
        messages.error(request, "You already reviewed this session.")
        return redirect("booking_list")
    form = ReviewForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                review = form.save(commit=False)
                review.booking = booking
                review.save()
                notify.review_received(booking)
            messages.success(request, f"Thanks. Your review of {booking.tutor.full_name} is posted.")
            return redirect("booking_list")
        messages.error(request, "Please choose a rating from 1 to 5.")
    return render(request, "bookings/review_form.html", {"form": form, "booking": booking})


@role_required("student")
def progress(request):
    """Student progress report (SDD F-08)."""
    return render(request, "bookings/progress.html", student_progress(request.user))


@login_required
def notification_list(request):
    notes = request.user.notifications.select_related("booking")[:50]
    return render(request, "bookings/notifications.html", {"notes": notes})


@login_required
@require_POST
def notification_read_all(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "All notifications marked as read.")
    return redirect("notifications")


@login_required
def notification_open(request, pk):
    """Mark one notification read and go to where it points."""
    note = get_object_or_404(Notification, pk=pk, user=request.user)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=["is_read"])
    link = note.link if note.link.startswith("/") and not note.link.startswith("//") else ""
    return redirect(link or "notifications")
