"""Email verification: signed, single-use links that expire after 24 hours.

The link carries the user id, the address being confirmed and a random nonce, signed with a timestamp.
The nonce is stored on the user and changes whenever a new link is sent or a link is used, so every
link works once and only the newest link works at all.
"""
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from .models import User

log = logging.getLogger(__name__)
SALT = "tutormatch.verify-email"


def target_email(user):
    """The address we are waiting to confirm: a pending change, or the sign-up address."""
    return user.pending_email or user.email


def make_token(user):
    return signing.dumps({"u": user.pk, "e": target_email(user), "n": user.verify_nonce}, salt=SALT, compress=True)


def resend_wait(user):
    """Seconds until another link may be sent (0 means now). Limits: once a minute and 5 an hour."""
    now = timezone.now()
    if user.verify_sent_at:
        wait = settings.EMAIL_VERIFY_RESEND_SECONDS - (now - user.verify_sent_at).total_seconds()
        if wait > 0:
            return int(wait) + 1
    if user.verify_window_start and now - user.verify_window_start < timedelta(hours=1):
        if user.verify_window_count >= settings.EMAIL_VERIFY_MAX_PER_HOUR:
            return int((user.verify_window_start + timedelta(hours=1) - now).total_seconds()) + 1
    return 0


def send_verification(request, user):
    """Make a fresh link (old ones stop working), email it and record the send for rate limiting."""
    now = timezone.now()
    user.verify_nonce = secrets.token_hex(16)
    user.verify_sent_at = now
    if not user.verify_window_start or now - user.verify_window_start >= timedelta(hours=1):
        user.verify_window_start, user.verify_window_count = now, 0
    user.verify_window_count += 1
    user.save(update_fields=["verify_nonce", "verify_sent_at", "verify_window_start", "verify_window_count"])
    link = request.build_absolute_uri(reverse("verify_confirm", args=[make_token(user)]))
    body = (f"Hi {user.first_name or user.username},\n\n"
            f"Confirm {target_email(user)} for your TutorMatch account by opening this link:\n\n{link}\n\n"
            "The link works once and expires in 24 hours. If you didn't ask for this, you can ignore this email.")
    try:
        send_mail("Confirm your TutorMatch email", body, settings.DEFAULT_FROM_EMAIL, [target_email(user)])
    except Exception:
        log.exception("Could not send verification email to user %s", user.pk)
        return False
    return True


class LinkError(Exception):
    pass


def confirm(token):
    """Check a link and apply it. Returns the user, or raises LinkError with a message for the page."""
    try:
        data = signing.loads(token, salt=SALT, max_age=settings.EMAIL_VERIFY_MAX_AGE)
    except signing.SignatureExpired:
        raise LinkError("This link has expired. Links work for 24 hours. Log in to get a new one.")
    except signing.BadSignature:
        raise LinkError("This link isn’t valid. Check that you copied the whole link from the email.")
    user = User.objects.filter(pk=data.get("u")).first()
    if not user or not user.verify_nonce or data.get("n") != user.verify_nonce:
        raise LinkError("This link has already been used or a newer one was sent. Use the newest email, or log in to get a new link.")
    email = data.get("e", "")
    if email == user.pending_email:
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise LinkError("Another account started using this address, so it can’t be added to yours.")
        user.email, user.pending_email = email, ""
    elif email != user.email:
        raise LinkError("This link is for an address that is no longer on your account.")
    user.email_verified = True
    user.verify_nonce = ""
    user.save(update_fields=["email", "pending_email", "email_verified", "verify_nonce"])
    return user
