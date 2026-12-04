from django.conf import settings
from django.db import models


class ActiveSubjects(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_archived=False)


class Subject(models.Model):
    """A subject that tutors can teach. Many tutors <-> many subjects.

    Subjects are archived, never deleted: archived ones disappear from filters and new profiles but stay on
    past bookings.
    """
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField("CIT-U course code", max_length=20, blank=True, help_text="e.g. CSIT 221")
    is_archived = models.BooleanField("archived", default=False)
    tutors = models.ManyToManyField(
        settings.AUTH_USER_MODEL, related_name="teaches", blank=True,
        limit_choices_to={"role": "tutor"},
    )

    objects = models.Manager()
    active = ActiveSubjects()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def label(self):
        return f"{self.name} ({self.code})" if self.code else self.name

class AvailabilitySlot(models.Model):
    """A weekly time window when a tutor can take sessions (SDD F-03)."""

    class Day(models.IntegerChoices):
        MON = 1, "Monday"
        TUE = 2, "Tuesday"
        WED = 3, "Wednesday"
        THU = 4, "Thursday"
        FRI = 5, "Friday"
        SAT = 6, "Saturday"
        SUN = 7, "Sunday"

    tutor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="slots",
                              limit_choices_to={"role": "tutor"})
    day_of_week = models.PositiveSmallIntegerField(choices=Day.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["day_of_week", "start_time"]
        constraints = [
            models.CheckConstraint(condition=models.Q(end_time__gt=models.F("start_time")), name="slot_end_after_start"),
            models.CheckConstraint(condition=models.Q(day_of_week__gte=1, day_of_week__lte=7), name="slot_valid_day"),
            models.UniqueConstraint(fields=["tutor", "day_of_week", "start_time"], name="slot_unique_start"),
        ]

    def __str__(self):
        return f"{self.get_day_of_week_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

    @property
    def short_day(self):
        return self.get_day_of_week_display()[:3]

    def covers(self, start, end):
        """True if the time range start-end fits inside this slot."""
        return self.start_time <= start and end <= self.end_time
