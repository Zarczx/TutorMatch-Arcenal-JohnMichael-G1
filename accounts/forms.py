import uuid
from io import BytesIO

from django import forms
from django.core.files.uploadedfile import InMemoryUploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import MAX_HOURLY_RATE, User
from .validators import domain_error, email_domain_allowed


def clean_cit_email(value, user=None):
    """Trim and lowercase, allow only the CIT-U domain (staff are exempt), and keep addresses unique."""
    email = (value or "").strip().lower()
    if not (user is not None and user.pk and user.is_exempt) and not email_domain_allowed(email):
        raise forms.ValidationError(domain_error())
    taken = User.objects.filter(email__iexact=email)
    if user is not None and user.pk:
        taken = taken.exclude(pk=user.pk)
    if taken.exists():
        raise forms.ValidationError("An account with this email already exists.")
    return email


class RegisterForm(UserCreationForm):
    role = forms.ChoiceField(choices=User.Role.choices, widget=forms.RadioSelect, initial=User.Role.STUDENT)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "username", "email", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True
        self.fields["email"].widget.attrs["placeholder"] = "name@cit.edu"
        self.fields["email"].label = "CIT-U email"
        self.fields["username"].help_text = "Letters, numbers and @ . + - _ only."
        self.fields["password1"].help_text = "At least 8 characters, not only numbers."
        self.fields["password2"].help_text = ""
        self.fields["password2"].label = "Confirm password"

    def clean_email(self):
        return clean_cit_email(self.cleaned_data["email"])


class ChangeEmailForm(forms.Form):
    """Used on the "Check your email" page when someone signed up with a typo."""
    email = forms.EmailField(label="New CIT-U email", widget=forms.EmailInput(attrs={"placeholder": "name@cit.edu"}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_email(self):
        return clean_cit_email(self.cleaned_data["email"], self.user)


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Username or email"
        self.fields["username"].widget.attrs.update({"placeholder": "maria or maria@cit.edu", "autofocus": True})
        self.fields["password"].widget.attrs["placeholder"] = "Your password"


class ProfileForm(forms.ModelForm):
    remove_photo = forms.BooleanField(required=False, label="Remove my photo")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "bio", "photo", "hourly_rate")
        widgets = {"bio": forms.Textarea(attrs={"rows": 3}),
                   "photo": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"})}
        labels = {"hourly_rate": "Rate per hour (₱)", "phone": "Contact number", "photo": "Profile photo"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["last_name"].required = True
        if self.instance.role != User.Role.TUTOR:
            del self.fields["hourly_rate"]
        else:
            self.fields["hourly_rate"].widget.attrs.update({"min": 0, "max": int(MAX_HOURLY_RATE), "step": 10})
            self.fields["hourly_rate"].help_text = f"Up to ₱{MAX_HOURLY_RATE:,.0f} per hour."

    def save(self, commit=True):
        old = User.objects.filter(pk=self.instance.pk).values_list("photo", flat=True).first() if self.instance.pk else ""
        current_email = User.objects.filter(pk=self.instance.pk).values_list("email", flat=True).first()
        user = super().save(commit=False)
        # A new address only replaces the old one after it is confirmed (staff accounts change straight away).
        self.email_change = None
        if current_email and user.email != current_email:
            if user.is_exempt:
                user.pending_email = ""
            else:
                self.email_change = user.email
                user.pending_email, user.email = user.email, current_email
        new_upload = "photo" in self.changed_data and self.cleaned_data.get("photo")
        if self.cleaned_data.get("remove_photo") and not new_upload:
            user.photo = None
        if commit:
            user.save()
            if old and old != (user.photo.name if user.photo else ""):
                try:
                    user.photo.storage.delete(old)  # tidy up the replaced file; a failure here is harmless
                except Exception:
                    pass
        return user

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if email == User.objects.filter(pk=self.instance.pk).values_list("email", flat=True).first():
            return email  # unchanged, so older accounts outside the domain can still save their profile
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Another account already uses this email.")
        return clean_cit_email(email, self.instance)

    def clean_hourly_rate(self):
        rate = self.cleaned_data.get("hourly_rate")
        if rate is not None and rate < 0:
            raise forms.ValidationError("The rate can’t be negative.")
        if rate is not None and rate > MAX_HOURLY_RATE:
            raise forms.ValidationError(f"The rate can’t be more than ₱{MAX_HOURLY_RATE:,.0f} per hour.")
        return rate

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "content_type"):  # a new upload, not the photo already saved
            if photo.size > PHOTO_MAX_BYTES:
                raise forms.ValidationError("Photo must be 5 MB or smaller.")
            if photo.content_type not in ("image/jpeg", "image/png", "image/webp"):
                raise forms.ValidationError("Photo must be a JPG, PNG, or WebP image.")
            photo = square_photo(photo, self.instance.pk)
        return photo


PHOTO_MAX_BYTES = 5 * 1024 * 1024
PHOTO_SIZE = 512


def square_photo(upload, user_id):
    """Center-crop to a square, resize to 512px and save as WebP under a new name (so caches never show the old one)."""
    try:
        img = Image.open(upload)
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError):
        raise forms.ValidationError("This file isn’t a readable image. Try a different JPG, PNG, or WebP.")
    img = ImageOps.fit(img.convert("RGB"), (PHOTO_SIZE, PHOTO_SIZE), Image.LANCZOS)
    out = BytesIO()
    img.save(out, "WEBP", quality=85, method=6)
    name = f"{user_id or 'new'}-{uuid.uuid4().hex[:12]}.webp"
    return InMemoryUploadedFile(out, "photo", name, "image/webp", out.tell(), None)