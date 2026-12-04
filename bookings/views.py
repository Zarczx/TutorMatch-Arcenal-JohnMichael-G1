from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User, bookable_tutors

from . import notify
from .forms import BookingForm, ReviewForm, SessionLogForm
from .models import Booking, Notification, overlapping
from .reports import student_progress

S = Booking.Status


@role_required("student")
def booking_create(request, tutor_id):
    """CREATE: a student requests a session with a tutor."""
    if request.user.needs_verification:  # also enforced by the account gate middleware
        return redirect("verify_email")
    tutor = get_object_or_404(bookable_tutors(), pk=tutor_id)
    if not tutor.teaches.exists():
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
    return render(request, "bookings/booking_form.html", {"form": form, "tutor": tutor, "heading": "Book a session"})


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
                  {"form": form, "tutor": booking.tutor, "heading": "Edit booking", "booking": booking})


@role_required("student")
@require_POST
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk, student=request.user)
    if booking.can_cancel:
        booking.status = S.CANCELLED
        booking.save(update_fields=["status", "updated_at"])
        notify.booking_cancelled(booking)
        messages.success(request, "Booking cancelled.")
    else:
        messages.error(request, "This booking can’t be cancelled.")
    return redirect("booking_list")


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
