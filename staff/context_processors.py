def staff_counts(request):
    """Items waiting for staff, for the sidebar badge. Only computed for staff users."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_staff):
        return {}
    from accounts.models import User
    from bookings.models import Report
    return {"staff_waiting": User.objects.filter(role="tutor", tutor_status=User.TutorStatus.PENDING).count()
            + Report.objects.exclude(status=Report.Status.RESOLVED).count()}
