from datetime import datetime, timedelta

from django.conf import settings
from django.core.validators import MaxLengthValidator
from django.db import models
from django.utils import timezone

from tutormatch.storage import private_storage


class Booking(models.Model):
    """A session request from a student to a tutor for one subject."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"

    DURATIONS = [(60, "1 hour"), (90, "1.5 hours"), (120, "2 hours")]

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings_made")
    tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings_received",
                              limit_choices_to={"role": "tutor"})
    subject = models.ForeignKey("directory.Subject", on_delete=models.PROTECT, related_name="bookings")
    date = models.DateField()
    start_time = models.TimeField()
    duration = models.PositiveSmallIntegerField(choices=DURATIONS, default=60)
    notes = models.TextField(blank=True, max_length=500, validators=[MaxLengthValidator(500)])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Cancellation record (cancellation policy)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="cancellations")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    is_late_cancellation = models.BooleanField("late cancellation", default=False)

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(student=models.F("tutor")), name="booking_student_not_tutor"),
            models.CheckConstraint(condition=models.Q(duration__in=[60, 90, 120]), name="booking_valid_duration"),
        ]
        indexes = [
            models.Index(fields=["tutor", "date"]),
            models.Index(fields=["student", "date"]),
        ]

    def __str__(self):
        return f"{self.subject} · {self.student} → {self.tutor} ({self.date})"

    @property
    def start_dt(self):
        return datetime.combine(self.date, self.start_time)

    @property
    def end_dt(self):
        return self.start_dt + timedelta(minutes=self.duration)

    @property
    def end_time(self):
        return self.end_dt.time()

    @property
    def starts_at(self):
        """Start as an aware datetime in Asia/Manila (the project time zone)."""
        return timezone.make_aware(self.start_dt)

    @property
    def ends_at(self):
        return timezone.make_aware(self.end_dt)

    def other_party(self, user):
        return self.tutor if user.pk == self.student_id else self.student

    def is_party(self, user):
        return user.pk in (self.student_id, self.tutor_id)

    # What the owner may still do, depending on status
    @property
    def can_edit(self):
        return self.status == self.Status.PENDING

    @property
    def can_cancel(self):
        """Pending requests can always be withdrawn; confirmed ones only outside the cancellation window."""
        from .policy import can_cancel_freely
        return self.status == self.Status.PENDING or can_cancel_freely(self)

    @property
    def in_late_window(self):
        from .policy import in_late_window
        return in_late_window(self)

    @property
    def can_delete(self):
        return self.status in (self.Status.PENDING, self.Status.DECLINED, self.Status.CANCELLED)

    @property
    def can_complete(self):
        return self.status == self.Status.CONFIRMED and self.date <= timezone.localdate()


def overlapping(queryset, day, start, minutes, exclude_pk=None):
    """Bookings in `queryset` that overlap the given time slot."""
    new_start = datetime.combine(day, start)
    new_end = new_start + timedelta(minutes=minutes)
    return [b for b in queryset.filter(date=day).exclude(pk=exclude_pk)
            if b.start_dt < new_end and new_start < b.end_dt]

class SessionLog(models.Model):
    """What the tutor records after a completed session (SDD F-06)."""
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="log")
    topics_covered = models.TextField(max_length=1000)
    understanding_before = models.PositiveSmallIntegerField()
    understanding_after = models.PositiveSmallIntegerField()
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-logged_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(understanding_before__gte=1, understanding_before__lte=10),
                                   name="log_before_1_10"),
            models.CheckConstraint(condition=models.Q(understanding_after__gte=1, understanding_after__lte=10),
                                   name="log_after_1_10"),
        ]

    def __str__(self):
        return f"Log for {self.booking}"

    @property
    def gain(self):
        return self.understanding_after - self.understanding_before


class Review(models.Model):
    """A student's rating of a completed session (SDD F-07)."""
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name="review")
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, max_length=600)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_1_5"),
        ]

    def __str__(self):
        return f"{self.rating}/5 for {self.booking}"


class Notification(models.Model):
    """An in-app notice that is also sent by email (SDD F-09)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")
    title = models.CharField(max_length=120)
    body = models.CharField(max_length=255, blank=True)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"])]

    def __str__(self):
        return f"{self.title} -> {self.user}"


class RescheduleRequest(models.Model):
    """A proposed new time for a confirmed session. The other person has to accept it."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for reply"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="reschedules")
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    start_time = models.TimeField()
    old_date = models.DateField()
    old_start_time = models.TimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["booking"], condition=models.Q(status="pending"),
                                               name="one_pending_reschedule_per_booking")]

    def __str__(self):
        return f"Move {self.booking_id} to {self.date} {self.start_time}"


def report_upload_to(instance, filename):
    return f"reports/{filename}"


class Report(models.Model):
    """A problem reported about a session (or, later, a chat)."""

    class Reason(models.TextChoices):
        TUTOR_NO_SHOW = "tutor_no_show", "The tutor didn’t show up"
        STUDENT_NO_SHOW = "student_no_show", "The student didn’t show up"
        INAPPROPRIATE = "inappropriate", "Inappropriate behaviour"
        PAYMENT = "payment", "Payment issue"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        UNDER_REVIEW = "under_review", "Under review"
        RESOLVED = "resolved", "Resolved"

    class Response(models.TextChoices):
        NONE = "", "No reply yet"
        CONFIRMED = "confirmed", "Confirmed"
        DISPUTED = "disputed", "Disputed"

    NO_SHOWS = (Reason.TUTOR_NO_SHOW, Reason.STUDENT_NO_SHOW)

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_made")
    reported_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports_against")
    booking = models.ForeignKey(Booking, null=True, blank=True, on_delete=models.SET_NULL, related_name="reports")
    conversation = models.ForeignKey("chat.Conversation", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="reports")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    description = models.TextField(max_length=2000, validators=[MaxLengthValidator(2000)])
    screenshot = models.FileField(upload_to=report_upload_to, storage=private_storage, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.RECEIVED)
    # The other side's answer to a no-show report (asked within 48 hours)
    response = models.CharField(max_length=10, choices=Response.choices, blank=True, default="")
    response_note = models.TextField(max_length=1000, blank=True)
    response_due = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    no_show_confirmed = models.BooleanField(default=False)
    # Outcome
    resolution = models.CharField(max_length=30, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"]), models.Index(fields=["reported_user", "created_at"])]

    def __str__(self):
        return f"{self.get_reason_display()} ({self.reporter} about {self.reported_user})"

    @property
    def is_no_show(self):
        return self.reason in self.NO_SHOWS

    @property
    def awaiting_response(self):
        return self.is_no_show and not self.response and self.response_due and timezone.now() < self.response_due

    @property
    def response_expired(self):
        return self.is_no_show and not self.response and self.response_due and timezone.now() >= self.response_due
