from django import forms

from core.models import SiteSettings
from directory.models import Subject


class NoteForm(forms.Form):
    note = forms.CharField(max_length=500, label="Note", widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, label="Note (required)", placeholder="", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["note"].label = label
        self.fields["note"].widget.attrs["placeholder"] = placeholder

    def clean_note(self):
        note = self.cleaned_data["note"].strip()
        if len(note) < 5:
            raise forms.ValidationError("Write a short note (at least 5 characters). It is kept in the audit log.")
        return note


class UserActionForm(NoteForm):
    ACTIONS = [("warn", "Warn"), ("suspend", "Suspend"), ("ban", "Ban"), ("reinstate", "Reinstate"),
               ("clear_flag", "Clear flag")]
    action = forms.ChoiceField(choices=ACTIONS)
    days = forms.IntegerField(min_value=1, max_value=365, required=False, label="Days")

    def clean(self):
        data = super().clean()
        if data.get("action") == "suspend" and not data.get("days"):
            self.add_error("days", "Choose how many days.")
        return data


class ReportActionForm(UserActionForm):
    ACTIONS = [("dismiss", "Dismiss"), ("warn", "Warn user"), ("suspend", "Suspend user"), ("ban", "Ban user")]
    action = forms.ChoiceField(choices=ACTIONS, widget=forms.RadioSelect, label="Outcome")
    confirm_no_show = forms.BooleanField(required=False, label="Count this as a confirmed no-show")


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ("name", "code")
        labels = {"name": "Subject name", "code": "Course code (optional)"}
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. Programming 1"}),
                   "code": forms.TextInput(attrs={"placeholder": "e.g. CSIT 221"})}

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if Subject.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("A subject with this name already exists. Merge them instead.")
        return name

    def clean_code(self):
        return " ".join(self.cleaned_data["code"].upper().split())


class MergeForm(forms.Form):
    source = forms.ModelChoiceField(Subject.objects.all(), label="Merge this subject", empty_label="Choose the duplicate")
    target = forms.ModelChoiceField(Subject.objects.all(), label="into this one (kept)", empty_label="Choose the one to keep")

    def clean(self):
        data = super().clean()
        if data.get("source") and data.get("source") == data.get("target"):
            raise forms.ValidationError("Choose two different subjects.")
        return data


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = ("min_hourly_rate", "max_hourly_rate", "cancellation_window_hours", "strike_threshold", "strike_window_days")
        labels = {"min_hourly_rate": "Minimum hourly rate (₱)", "max_hourly_rate": "Maximum hourly rate (₱)",
                  "cancellation_window_hours": "Cancellation window (hours)", "strike_threshold": "Strikes before review",
                  "strike_window_days": "Strikes count for (days)"}
