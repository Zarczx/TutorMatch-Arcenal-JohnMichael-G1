from django import forms

from .models import AvailabilitySlot, Subject


class TutorSubjectsForm(forms.Form):
    subjects = forms.ModelMultipleChoiceField(
        queryset=Subject.active.all(), widget=forms.CheckboxSelectMultiple,
        required=False, label="",
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["subjects"].initial = list(user.teaches.values_list("pk", flat=True))

    def save(self):
        archived = list(self.user.teaches.filter(is_archived=True))  # keep links to archived subjects as they were
        self.user.teaches.set(list(self.cleaned_data["subjects"]) + archived)


class AvailabilitySlotForm(forms.ModelForm):
    class Meta:
        model = AvailabilitySlot
        fields = ("day_of_week", "start_time", "end_time")
        labels = {"day_of_week": "Day", "start_time": "From", "end_time": "Until"}
        widgets = {
            "start_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "end_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }

    def __init__(self, *args, tutor, **kwargs):
        super().__init__(*args, **kwargs)
        self.tutor = tutor
        self.fields["day_of_week"].choices = [("", "Choose a day")] + list(AvailabilitySlot.Day.choices)

    def clean(self):
        data = super().clean()
        day, start, end = data.get("day_of_week"), data.get("start_time"), data.get("end_time")
        if not (day and start and end):
            return data
        if end <= start:
            self.add_error("end_time", "The end time must be after the start time.")
            return data
        clash = AvailabilitySlot.objects.filter(tutor=self.tutor, day_of_week=day,
                                                start_time__lt=end, end_time__gt=start)
        if self.instance.pk:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("This overlaps a time you already added for that day.")
        return data

    def save(self, commit=True):
        slot = super().save(commit=False)
        slot.tutor = self.tutor
        if commit:
            slot.save()
        return slot
