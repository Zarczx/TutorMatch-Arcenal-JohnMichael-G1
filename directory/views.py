from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, F, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User, bookable_tutors
from bookings.models import Booking, Review
from bookings.reports import rating_breakdown

from .forms import AvailabilitySlotForm, TutorSubjectsForm
from .models import AvailabilitySlot, Subject

SORTS = [("rating", "Top rated"), ("rate", "Lowest rate"), ("sessions", "Most sessions"), ("name", "Name")]


def with_stats(qs):
    """Annotate tutors with average rating, review count and completed sessions (subqueries keep counts exact)."""
    reviews = Review.objects.filter(booking__tutor=OuterRef("pk")).values("booking__tutor")
    done = Booking.objects.filter(tutor=OuterRef("pk"), status="completed").values("tutor")
    return qs.annotate(
        avg_rating=Subquery(reviews.annotate(a=Avg("rating")).values("a")[:1]),
        review_count=Coalesce(Subquery(reviews.annotate(n=Count("id")).values("n")[:1], output_field=IntegerField()), 0),
        sessions_done=Coalesce(Subquery(done.annotate(n=Count("id")).values("n")[:1], output_field=IntegerField()), 0),
    )


@role_required("student")
def tutor_list(request):
    """Students search tutors by subject or keyword, filter by rate, rating and day, and sort (SDD F-04)."""
    q = request.GET.get("q", "").strip()
    subject_id = request.GET.get("subject", "")
    sort = request.GET.get("sort", "rating")
    day = request.GET.get("day", "")
    min_rating = request.GET.get("min_rating", "")
    try:
        max_rate = Decimal(request.GET.get("max_rate", "")) if request.GET.get("max_rate") else None
    except InvalidOperation:
        max_rate = None

    tutors = bookable_tutors()
    if subject_id.isdigit():
        tutors = tutors.filter(teaches__pk=int(subject_id))
    if q:
        tutors = tutors.filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q)
            | Q(bio__icontains=q) | Q(teaches__name__icontains=q)
        )
    if day.isdigit() and 1 <= int(day) <= 7:
        tutors = tutors.filter(slots__day_of_week=int(day))
    if max_rate is not None:
        tutors = tutors.filter(hourly_rate__lte=max_rate)
    ids = tutors.values("pk")
    tutors = with_stats(User.objects.filter(pk__in=ids)).prefetch_related("teaches", "slots")
    if min_rating in ("3", "4", "4.5"):
        tutors = tutors.filter(avg_rating__gte=float(min_rating))
    if sort == "rate":
        tutors = tutors.order_by(F("hourly_rate").asc(nulls_last=True), "first_name")
    elif sort == "sessions":
        tutors = tutors.order_by("-sessions_done", "first_name")
    elif sort == "name":
        tutors = tutors.order_by("first_name", "last_name")
    else:
        sort = "rating"
        tutors = tutors.order_by(F("avg_rating").desc(nulls_last=True), "-review_count", "first_name")
    return render(request, "directory/tutor_list.html", {
        "tutors": tutors, "subjects": Subject.active.all(), "days": AvailabilitySlot.Day.choices,
        "q": q, "subject_id": subject_id, "sort": sort, "sorts": SORTS, "day": day,
        "max_rate": request.GET.get("max_rate", ""), "min_rating": min_rating,
        "filtered": any([q, subject_id, day, max_rate is not None, min_rating]),
    })


@login_required
def tutor_detail(request, pk):
    """A tutor's public profile: subjects, availability, ratings and reviews."""
    # Students see only tutors who can take bookings; a tutor can always preview their own page.
    visible = bookable_tutors() | User.objects.filter(pk=request.user.pk, role="tutor")
    tutor = get_object_or_404(with_stats(User.objects.filter(pk__in=visible.values("pk"))), pk=pk)
    reviews = Review.objects.filter(booking__tutor=tutor).select_related("booking__student", "booking__subject")
    return render(request, "directory/tutor_detail.html", {
        "tutor": tutor, "reviews": reviews[:20], "breakdown": rating_breakdown(tutor),
        "slots": tutor.slots.all(), "subjects": tutor.teaches.filter(is_archived=False),
        "days": AvailabilitySlot.Day.choices,
    })


@role_required("tutor")
def my_subjects(request):
    """Tutors choose which subjects they teach."""
    form = TutorSubjectsForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your subjects were updated.")
        return redirect("my_subjects")
    return render(request, "directory/my_subjects.html", {"form": form})


@role_required("tutor")
def availability(request):
    """Tutors add and remove weekly availability slots (SDD F-03)."""
    form = AvailabilitySlotForm(request.POST or None, tutor=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Availability added.")
            return redirect("availability")
        messages.error(request, "Please fix the highlighted fields.")
    slots = request.user.slots.all()
    week = [(value, label, [s for s in slots if s.day_of_week == value]) for value, label in AvailabilitySlot.Day.choices]
    return render(request, "directory/availability.html", {"form": form, "week": week, "count": len(slots)})


@role_required("tutor")
@require_POST
def availability_delete(request, pk):
    slot = get_object_or_404(AvailabilitySlot, pk=pk, tutor=request.user)
    slot.delete()
    messages.success(request, "Availability removed.")
    return redirect("availability")
