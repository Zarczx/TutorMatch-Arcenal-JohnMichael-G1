"""Create or update the staff account named in DJANGO_SUPERUSER_* env vars (Render's free plan has no shell).

Unlike `createsuperuser --no-input`, this also works when the username is already taken: that account is
made a superuser and its password is set from DJANGO_SUPERUSER_PASSWORD. Running it again is harmless.
"""
import os

from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Create or promote the staff account from DJANGO_SUPERUSER_USERNAME, _EMAIL and _PASSWORD."

    def handle(self, *args, **options):
        username = os.getenv("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.getenv("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.getenv("DJANGO_SUPERUSER_EMAIL", "").strip()
        if not username or not password:
            self.stdout.write("DJANGO_SUPERUSER_USERNAME or _PASSWORD not set; no staff account changes.")
            return
        user = User.objects.filter(username__iexact=username).first()
        created = user is None
        if created:
            user = User(username=username)
        if email and (created or not user.email):
            user.email = email
        user.is_staff = user.is_superuser = user.is_active = True
        user.email_verified = True
        user.set_password(password)
        user.save()
        self.stdout.write(f"Staff account “{user.username}” {'created' if created else 'updated'}.")
