from datetime import time

from django import forms
from django.utils import timezone

from datetime import datetime, timedelta

from tutormatch.files import clean_image

from . import policy
from .models import Booking, Report, Review, SessionLog, overlapping


def fits_availability(tutor, day, start, minutes):
    """If the tutor has set weekly availability, the session must fit inside one slot."""
    slots = list(tutor.slots.all())
    if not slots:
        return True
    end = (datetime.combine(day, start) + timedelta(minutes=minutes)).time()
    if end <= start:  # runs past midnight
        return False
    return any(s.day_of_week == day.isoweekday() and s.covers(start, end) for s in slots)


def slot_problem(tutor, student, day, start, minutes, exclude_pk=None):
    """Why a session can't go at this time, as (field or None, message), or None if it can."""
    now = timezone.localtime()
    if day < now.date():
        return "date", "The date can’t be in the past."
    if not time(7, 0) <= start <= time(20, 0):
        return "start_time", "Sessions can start between 7:00 AM and 8:00 PM."
    if day == now.date() and start <= now.time():
        return "start_time", "The start time must be in the future."
    if not fits_availability(tutor, day, start, minutes):
        return "start_time", "This time is outside the tutor’s weekly availability."
    if overlapping(Booking.objects.filter(tutor=tutor, status=Booking.Status.CONFIRMED), day, start, minutes, exclude_pk):
        return None, "This tutor already has a confirmed session at that time."
    if overlapping(Booking.objects.filter(student=student, status__in=[Booking.Status.PENDING, Booking.Status.CONFIRMED]),
                   day, start, minutes, exclude_pk):
        return None, "You already have a booking at that time."
    return None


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
        self.fields["subject"].queryset = tutor.teaches.filter(is_archived=False)  # subjects this tutor teaches now
        self.fields["subject"].empty_label = "Choose a subject"
        if not self.instance.pk:  # new requests must accept the cancellation policy
            self.fields["accept_policy"] = forms.BooleanField(
                label="I understand the cancellation policy",
                error_messages={"required": "Please confirm you understand the cancellation policy."})
    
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
        problem = slot_problem(self.tutor, self.student, day, start, minutes, self.instance.pk)
        if problem and problem[0] != "date":  # the date itself is checked in clean_date
            self.add_error(problem[0], problem[1])
        return data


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


class CancelForm(forms.Form):
    reason = forms.CharField(max_length=300, required=False, label="Reason (optional)",
                             widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Let them know why"}))


class LateCancelForm(forms.Form):
    reason = forms.CharField(max_length=300, label="What happened?",
                             widget=forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. I’m sick and can’t come today"}))

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()
        if len(reason) < 5:
            raise forms.ValidationError("Please give a short reason (at least 5 characters).")
        return reason


class RescheduleForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), label="New date")
    start_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"), label="New start time")

    def __init__(self, *args, booking, **kwargs):
        super().__init__(*args, **kwargs)
        self.booking = booking

    def clean(self):
        data = super().clean()
        b, day, start = self.booking, data.get("date"), data.get("start_time")
        if not (day and start):
            return data
        if (day, start) == (b.date, b.start_time):
            raise forms.ValidationError("Pick a different time from the current one.")
        problem = slot_problem(b.tutor, b.student, day, start, b.duration, b.pk)
        if problem:
            self.add_error(problem[0], problem[1])
            return data
        new_start = timezone.make_aware(datetime.combine(day, start))
        if new_start - timezone.now() < timedelta(hours=policy.window_hours()):
            self.add_error("start_time", f"The new time must be at least {policy.window_hours()} hours from now.")
        return data


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ("reason", "description", "screenshot")
        labels = {"reason": "What went wrong?", "screenshot": "Screenshot (optional)"}
        widgets = {"reason": forms.RadioSelect,
                   "description": forms.Textarea(attrs={"rows": 5, "placeholder": "Tell us what happened, with times if you can."}),
                   "screenshot": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}

    def __init__(self, *args, reporter, booking=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.reporter, self.booking = reporter, booking
        choices = list(Report.Reason.choices)
        # Only the other side's no-show can be reported, and only on a session.
        drop = {Report.Reason.TUTOR_NO_SHOW, Report.Reason.STUDENT_NO_SHOW}
        if booking is not None:
            drop.discard(Report.Reason.STUDENT_NO_SHOW if reporter.pk == booking.tutor_id else Report.Reason.TUTOR_NO_SHOW)
        self.fields["reason"].choices = [c for c in choices if c[0] not in drop]
        self.fields["description"].help_text = "Required. Up to 2,000 characters."

    def clean_description(self):
        text = self.cleaned_data["description"].strip()
        if len(text) < 10:
            raise forms.ValidationError("Please describe what happened (at least 10 characters).")
        return text

    def clean_screenshot(self):
        shot = self.cleaned_data.get("screenshot")
        if shot and hasattr(shot, "content_type"):
            shot = clean_image(shot, "report")
        return shot


class ReportResponseForm(forms.Form):
    answer = forms.ChoiceField(choices=[("confirmed", "Yes, I missed the session"),
                                        ("disputed", "No, that’s not what happened")], widget=forms.RadioSelect,
                               label="Is this right?")
    note = forms.CharField(max_length=1000, required=False, label="Anything to add? (optional)",
                           widget=forms.Textarea(attrs={"rows": 3}))
