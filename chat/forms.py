from django import forms

from tutormatch.files import clean_image

from .models import MAX_LENGTH


class MessageForm(forms.Form):
    body = forms.CharField(required=False, max_length=MAX_LENGTH, strip=True,
                           widget=forms.Textarea(attrs={"rows": 1, "maxlength": MAX_LENGTH,
                                                        "placeholder": "Write a message", "aria-label": "Message"}),
                           error_messages={"max_length": f"Messages can be up to {MAX_LENGTH:,} characters."})
    image = forms.FileField(required=False, widget=forms.ClearableFileInput(
        attrs={"accept": "image/jpeg,image/png,image/webp"}))

    def clean_image(self):
        upload = self.cleaned_data.get("image")
        return clean_image(upload, "chat", max_side=1600) if upload else None

    def clean(self):
        data = super().clean()
        if not self.errors and not data.get("body") and not data.get("image"):
            raise forms.ValidationError("Write a message or attach an image.")
        return data
