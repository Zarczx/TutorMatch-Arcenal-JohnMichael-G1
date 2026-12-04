from django.core.management.base import BaseCommand

from chat.services import send_unread_emails


class Command(BaseCommand):
    help = "Email people about chat messages still unread after 15 minutes (one email per conversation)."

    def handle(self, *args, **options):
        self.stdout.write(f"Sent {send_unread_emails()} email(s).")
