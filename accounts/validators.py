from django.conf import settings


def allowed_domains():
    return [d.strip().lower() for d in settings.ALLOWED_EMAIL_DOMAINS if d.strip()]


def domain_error():
    return f"Use your CIT-U email (name@{allowed_domains()[0]})."


def email_domain_allowed(email):
    """True only if the part after the single @ is exactly one of the allowed domains (no subdomains or look-alikes)."""
    email = (email or "").strip().lower()
    if email.count("@") != 1:
        return False
    local, domain = email.split("@")
    return bool(local) and domain in allowed_domains()
