from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from tutormatch.storage import private_storage


def unrestricted(qs, prefix=""):
    """Leave out banned users and users whose suspension hasn't ended."""
    return qs.filter(**{f"{prefix}is_banned": False}).filter(
        Q(**{f"{prefix}suspended_until__isnull": True}) | Q(**{f"{prefix}suspended_until__lte": timezone.now()}))


def bookable_tutors():
    """Tutors who may appear in Find tutors and receive bookings: verified, approved and not restricted.

    The email check follows REQUIRE_EMAIL_VERIFICATION, so turning verification off doesn't hide new tutors.
    """
    qs = User.objects.filter(role=User.Role.TUTOR, is_active=True, tutor_status=User.TutorStatus.APPROVED)
    if settings.REQUIRE_EMAIL_VERIFICATION:
        qs = qs.filter(email_verified=True)
    return unrestricted(qs)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        TUTOR = "tutor", "Tutor"

    class TutorStatus(models.TextChoices):
        PENDING = "pending_review", "Under review"
        APPROVED = "approved", "Approved"
        CHANGES = "changes_requested", "Changes requested"
        REJECTED = "rejected", "Rejected"
        REVOKED = "revoked", "Approval revoked"

    class YearLevel(models.TextChoices):
        Y1 = "1", "1st year"
        Y2 = "2", "2nd year"
        Y3 = "3", "3rd year"
        Y4 = "4", "4th year"
        OTHER = "other", "Other"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    phone = models.CharField("contact number", max_length=20, blank=True)
    bio = models.TextField(blank=True)
    photo = models.ImageField(upload_to="profiles/", blank=True)
    subjects = models.CharField(max_length=255, blank=True, help_text="Comma-separated")
    # The allowed range is SiteSettings.min_hourly_rate to max_hourly_rate (checked in clean() and the profile form).
    hourly_rate = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True,
                                      validators=[MinValueValidator(0)])
    year_level = models.CharField(max_length=10, choices=YearLevel.choices, blank=True)
    availability = models.CharField(max_length=255, blank=True, help_text="e.g. Mon 2-5pm, Sat 9am-12pm")
    onboarded = models.BooleanField(default=False)

    # Email verification (only @cit.edu addresses). A new address waits in pending_email until it is confirmed.
    email_verified = models.BooleanField(default=False)
    pending_email = models.EmailField(blank=True)
    verify_nonce = models.CharField(max_length=32, blank=True, editable=False)
    verify_sent_at = models.DateTimeField(null=True, blank=True, editable=False)
    verify_window_start = models.DateTimeField(null=True, blank=True, editable=False)
    verify_window_count = models.PositiveSmallIntegerField(default=0, editable=False)

    # Tutor approval: new tutors start under review and can't be found or booked until staff approve them.
    tutor_status = models.CharField(max_length=20, choices=TutorStatus.choices, default=TutorStatus.PENDING)
    tutor_status_reason = models.CharField(max_length=500, blank=True)
    tutor_submitted_at = models.DateTimeField(null=True, blank=True)
    tutor_reviewed_at = models.DateTimeField(null=True, blank=True)

    # Restrictions set by staff. Restricted users only see a page explaining why.
    suspended_until = models.DateTimeField(null=True, blank=True)
    is_banned = models.BooleanField("banned", default=False)
    restriction_reason = models.CharField(max_length=500, blank=True)

    # Set automatically when strikes reach the threshold (or by staff); cleared by staff after review.
    flagged_at = models.DateTimeField(null=True, blank=True)
    flag_reason = models.CharField(max_length=255, blank=True)

    @property
    def is_suspended(self):
        return bool(self.suspended_until and self.suspended_until > timezone.now())

    @property
    def is_restricted(self):
        return self.is_banned or self.is_suspended

    @property
    def is_approved_tutor(self):
        return self.role == self.Role.TUTOR and self.tutor_status == self.TutorStatus.APPROVED

    def clean(self):
        super().clean()
        if self.role == self.Role.TUTOR and self.hourly_rate is not None:
            from core.models import SiteSettings
            s = SiteSettings.load()
            if not s.min_hourly_rate <= self.hourly_rate <= s.max_hourly_rate:
                raise ValidationError({"hourly_rate": f"The rate must be between ₱{s.min_hourly_rate:,.0f} and "
                                                      f"₱{s.max_hourly_rate:,.0f} per hour."})

    @property
    def is_exempt(self):
        """Staff accounts skip the domain rule and the verification step."""
        return self.is_staff or self.is_superuser

    @property
    def needs_verification(self):
        from django.conf import settings
        return settings.REQUIRE_EMAIL_VERIFICATION and not self.email_verified and not self.is_exempt

    @property
    def initials(self):
        return ((self.first_name[:1] + self.last_name[:1]) or self.username[:2]).upper()

    @property
    def day_set(self):
        """Weekdays (1 = Monday) with at least one availability slot. Uses prefetched slots when present."""
        return {s.day_of_week for s in self.slots.all()}

    @property
    def full_name(self):
        return self.get_full_name() or self.username

    @property
    def checklist(self):
        """Returns the profile steps and whether each one is done."""
        if self.role == self.Role.TUTOR:
            items = [
                ("Choose your subjects", self.teaches.exists(), "my_subjects"),
                ("Set your hourly rate", self.hourly_rate is not None, "profile_edit"),
                ("Add a bio", bool(self.bio), "profile_edit"),
                ("Add a contact number", bool(self.phone), "profile_edit"),
            ]
        else:
            items = [
                ("Add a bio", bool(self.bio), "profile_edit"),
                ("Add a contact number", bool(self.phone), "profile_edit"),
            ]
        return items

    @property
    def progress(self):
        items = self.checklist
        done = sum(1 for _, ok, _ in items if ok)
        return int(done * 100 / len(items))

class TutorProof(models.Model):
    """Proof of grades or dean's list that a tutor uploads for staff to check. Private file."""
    tutor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="proofs")
    file = models.FileField(upload_to="proofs/", storage=private_storage)
    original_name = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.original_name} ({self.tutor})"

    @property
    def is_pdf(self):
        return self.file.name.lower().endswith(".pdf")
