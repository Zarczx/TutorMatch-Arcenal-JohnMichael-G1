"""Numbers for the dashboards and reports (SDD F-08)."""
from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from directory.models import Subject

from .models import Booking, Review, SessionLog

S = Booking.Status


def tutor_rating(tutor):
    agg = Review.objects.filter(booking__tutor=tutor).aggregate(avg=Avg("rating"), n=Count("id"))
    return {"avg": round(agg["avg"], 1) if agg["avg"] else None, "count": agg["n"]}


def rating_breakdown(tutor):
    counts = dict(Review.objects.filter(booking__tutor=tutor).values_list("rating").annotate(n=Count("id")))
    total = sum(counts.values()) or 1
    return [{"stars": s, "count": counts.get(s, 0), "pct": round(counts.get(s, 0) * 100 / total)} for s in range(5, 0, -1)]


def _base(user):
    is_tutor = user.role == "tutor"
    qs = (Booking.objects.filter(tutor=user) if is_tutor else Booking.objects.filter(student=user))
    return is_tutor, qs.select_related("student", "tutor", "subject")


def summary(user):
    is_tutor, qs = _base(user)
    today = timezone.localdate()
    completed = qs.filter(status=S.COMPLETED)
    minutes = sum(completed.values_list("duration", flat=True))
    return {
        "is_tutor": is_tutor,
        "stats": {
            "pending": qs.filter(status=S.PENDING).count(),
            "upcoming": qs.filter(status=S.CONFIRMED, date__gte=today).count(),
            "completed": completed.count(),
            "hours": round(minutes / 60, 1),
        },
        "upcoming": list(qs.filter(status__in=[S.PENDING, S.CONFIRMED], date__gte=today)
                         .order_by("date", "start_time")[:8]),
    }


def student_progress(student):
    """Student progress report: understanding before and after each logged session."""
    logs = list(SessionLog.objects.filter(booking__student=student)
                .select_related("booking__subject", "booking__tutor").order_by("booking__date", "booking__start_time"))
    by_subject = (SessionLog.objects.filter(booking__student=student)
                  .values(name=F("booking__subject__name"))
                  .annotate(before=Avg("understanding_before"), after=Avg("understanding_after"), n=Count("id"))
                  .order_by("name"))
    gains = [l.gain for l in logs]
    return {
        "logs": logs,
        "recent_logs": logs[-4:],
        "by_subject": [dict(s, before=round(s["before"], 1), after=round(s["after"], 1),
                            gain=round(s["after"] - s["before"], 1)) for s in by_subject],
        "avg_gain": round(sum(gains) / len(gains), 1) if gains else None,
        "to_review": Booking.objects.filter(student=student, status=S.COMPLETED, review__isnull=True)
                                    .select_related("tutor", "subject"),
    }


def tutor_performance(tutor):
    """Tutor performance report: ratings, student gains and sessions per subject."""
    logs = SessionLog.objects.filter(booking__tutor=tutor)
    gain = logs.aggregate(b=Avg("understanding_before"), a=Avg("understanding_after"))
    per_subject = list(Booking.objects.filter(tutor=tutor, status=S.COMPLETED)
                       .values(name=F("subject__name")).annotate(n=Count("id")).order_by("-n", "name"))
    top = max((s["n"] for s in per_subject), default=0) or 1
    for s in per_subject:
        s["pct"] = round(s["n"] * 100 / top)
    return {
        "rating": tutor_rating(tutor),
        "breakdown": rating_breakdown(tutor),
        "avg_gain": round(gain["a"] - gain["b"], 1) if gain["a"] is not None else None,
        "students": Booking.objects.filter(tutor=tutor, status=S.COMPLETED).values("student").distinct().count(),
        "per_subject": per_subject,
        "reviews": Review.objects.filter(booking__tutor=tutor).select_related("booking__student", "booking__subject")[:6],
        "to_log": Booking.objects.filter(tutor=tutor, status=S.COMPLETED, log__isnull=True)
                                 .select_related("student", "subject"),
    }


def sessions_per_subject():
    """Sessions-per-subject report across the whole system (shown to tutors and admins)."""
    rows = list(Subject.objects.annotate(n=Count("bookings", filter=Q(bookings__status=S.COMPLETED)))
                .filter(n__gt=0).order_by("-n", "name").values("name", "n"))
    top = max((r["n"] for r in rows), default=0) or 1
    for r in rows:
        r["pct"] = round(r["n"] * 100 / top)
    return rows
