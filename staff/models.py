from django.conf import settings
from django.db import models


class StaffAction(models.Model):
    """Audit log: every staff action, who did it, when, and the note they gave."""

    class Kind(models.TextChoices):
        TUTOR_APPROVED = "tutor_approved", "Approved tutor"
        TUTOR_CHANGES = "tutor_changes", "Requested changes"
        TUTOR_REJECTED = "tutor_rejected", "Rejected tutor"
        TUTOR_REVOKED = "tutor_revoked", "Revoked approval"
        SUBJECT_ADDED = "subject_added", "Added subject"
        SUBJECT_EDITED = "subject_edited", "Edited subject"
        SUBJECT_ARCHIVED = "subject_archived", "Archived subject"
        SUBJECT_RESTORED = "subject_restored", "Restored subject"
        SUBJECT_MERGED = "subject_merged", "Merged subjects"
        SETTINGS_CHANGED = "settings_changed", "Changed settings"
        REPORT_REVIEW = "report_review", "Started reviewing report"
        REPORT_DISMISSED = "report_dismissed", "Dismissed report"
        USER_WARNED = "user_warned", "Warned user"
        USER_SUSPENDED = "user_suspended", "Suspended user"
        USER_BANNED = "user_banned", "Banned user"
        USER_REINSTATED = "user_reinstated", "Reinstated user"
        FLAG_CLEARED = "flag_cleared", "Cleared flag"
        NO_SHOW_CONFIRMED = "no_show_confirmed", "Confirmed no-show"
        CHAT_VIEWED = "chat_viewed", "Viewed chat"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="staff_actions")
    kind = models.CharField(max_length=30, choices=Kind.choices)
    note = models.TextField(blank=True)
    target_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="staff_actions_about")
    report = models.ForeignKey("bookings.Report", null=True, blank=True, on_delete=models.SET_NULL, related_name="actions")
    subject = models.ForeignKey("directory.Subject", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_user", "created_at"])]
        permissions = [
            ("review_tutors", "Can approve, reject and revoke tutors"),
            ("manage_subjects", "Can add, rename, archive and merge subjects"),
            ("manage_reports", "Can review and resolve reports"),
            ("manage_users", "Can warn, suspend, ban and reinstate users"),
            ("change_site_settings", "Can change site settings"),
            ("view_chats", "Can read a conversation from a report"),
        ]

    def __str__(self):
        return f"{self.actor} · {self.get_kind_display()} · {self.created_at:%Y-%m-%d %H:%M}"
