"""Send email through Brevo's HTTP API (https://developers.brevo.com/reference/sendtransacemail).

Render's free plan blocks outbound SMTP ports, so an HTTP API is the only way to deliver mail from there.
Set BREVO_API_KEY and DEFAULT_FROM_EMAIL (a sender address verified in Brevo) to turn it on.
"""
import logging
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

log = logging.getLogger(__name__)
API_URL = "https://api.brevo.com/v3/smtp/email"


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            name, address = parseaddr(message.from_email or settings.DEFAULT_FROM_EMAIL)
            payload = {
                "sender": {"email": address, **({"name": name} if name else {})},
                "to": [{"email": parseaddr(r)[1]} for r in message.to],
                "subject": message.subject,
                "textContent": message.body,
            }
            for content, mimetype in getattr(message, "alternatives", []):
                if mimetype == "text/html":
                    payload["htmlContent"] = content
            try:
                r = requests.post(API_URL, json=payload, timeout=15,
                                  headers={"api-key": settings.BREVO_API_KEY, "accept": "application/json"})
                r.raise_for_status()
                sent += 1
            except Exception:
                log.exception("Brevo could not send email to %s", message.to)
                if not self.fail_silently:
                    raise
        return sent
