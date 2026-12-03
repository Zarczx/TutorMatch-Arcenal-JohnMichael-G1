from django.shortcuts import render


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    return render(request, "500.html", status=500)

def landing(request):
    """Public landing page with live numbers from the database."""
    from accounts.models import User
    from bookings.models import Booking, Review
    from directory.models import Subject
    from django.db.models import Avg

    avg = Review.objects.aggregate(a=Avg("rating"))["a"]
    return render(request, "landing.html", {
        "tutor_count": User.objects.filter(role="tutor", is_active=True).count(),
        "subject_names": list(Subject.objects.values_list("name", flat=True)[:16]),
        "session_count": Booking.objects.filter(status="completed").count(),
        "avg_rating": round(avg, 1) if avg else None,
    })
