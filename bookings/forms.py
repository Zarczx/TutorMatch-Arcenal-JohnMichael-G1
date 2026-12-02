from datetime import time

from django import forms
from django.utils import timezone

from datetime import datetime, timedelta

from .models import Booking, Review, SessionLog, overlapping


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ("subject", "date", "start_time", "duration", "notes")
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "start_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "What do you need help with?"}),
        }

    def __init__(self, *args, tutor, student, **kwargs):
        super().__init__(*args, **kwargs)
        self.tutor, self.student = tutor, student
        self.fields["subject"].queryset = tutor.teaches.all()  # only subjects this tutor teaches
        self.fields["subject"].empty_label = "Choose a subject"
    
    def clean_notes(self):
        return self.cleaned_data.get("notes", "").strip()
    
    def clean_date(self):
        day = self.cleaned_data["date"]
        if day < timezone.localdate():
            raise forms.ValidationError("The date can’t be in the past.")
        return day

    def clean(self):
        data = super().clean()
        day, start, minutes = data.get("date"), data.get("start_time"), data.get("duration")
        if not (day and start and minutes):
            return data
        now = timezone.localtime()
        if not time(7, 0) <= start <= time(20, 0):
            self.add_error("start_time", "Sessions can start between 7:00 AM and 8:00 PM.")
        elif day == now.date() and start <= now.time():
            self.add_error("start_time", "The start time must be in the future.")
        elif not self.fits_availability(day, start, minutes):
            self.add_error("start_time", "This time is outside the tutor’s weekly availability.")
        elif overlapping(Booking.objects.filter(tutor=self.tutor, status=Booking.Status.CONFIRMED),
                         day, start, minutes, self.instance.pk):
            raise forms.ValidationError("This tutor already has a confirmed session at that time.")
        elif overlapping(Booking.objects.filter(student=self.student,
                         status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED]),
                         day, start, minutes, self.instance.pk):
            raise forms.ValidationError("You already have a booking at that time.")
        return data

    def fits_availability(self, day, start, minutes):
        """If the tutor has set weekly availability, the session must fit inside one slot."""
        slots = list(self.tutor.slots.all())
        if not slots:
            return True
        end = (datetime.combine(day, start) + timedelta(minutes=minutes)).time()
        if end <= start:  # runs past midnight
            return False
        return any(s.day_of_week == day.isoweekday() and s.covers(start, end) for s in slots)


SCALE = [(n, str(n)) for n in range(1, 11)]


class SessionLogForm(forms.ModelForm):
    understanding_before = forms.TypedChoiceField(choices=SCALE, coerce=int, widget=forms.RadioSelect, label="Understanding before (1 to 10)")
    understanding_after = forms.TypedChoiceField(choices=SCALE, coerce=int, widget=forms.RadioSelect, label="Understanding after (1 to 10)")

    class Meta:
        model = SessionLog
        fields = ("topics_covered", "understanding_before", "understanding_after")
        labels = {"topics_covered": "Topics covered"}
        widgets = {"topics_covered": forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. linked lists, stacks, recursion basics"})}

    def clean_topics_covered(self):
        topics = self.cleaned_data["topics_covered"].strip()
        if not topics:
            raise forms.ValidationError("List at least one topic you covered.")
        return topics


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(choices=[(n, str(n)) for n in range(5, 0, -1)], coerce=int,
                                    widget=forms.RadioSelect, label="Your rating")

    class Meta:
        model = Review
        fields = ("rating", "comment")
        labels = {"comment": "Written review (optional)"}
        widgets = {"comment": forms.Textarea(attrs={"rows": 4, "placeholder": "What helped? What could be better?"})}

    def clean_comment(self):
        return self.cleaned_data.get("comment", "").strip()
