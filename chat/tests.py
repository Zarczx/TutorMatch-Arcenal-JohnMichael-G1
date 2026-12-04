import shutil
import tempfile
from datetime import time, timedelta
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import Permission
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import User
from bookings.models import Booking, Notification, Report
from directory.models import Subject
from staff.models import StaffAction

from . import services
from .models import Block, Conversation, Message

PW = "Tut0rMatch#2026"
TMP = tempfile.mkdtemp()
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP}},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP + "/p"}},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
AJAX = {"HTTP_X_REQUESTED_WITH": "fetch"}


def png(size=(40, 30)):
    out = BytesIO()
    Image.new("RGB", size, (20, 120, 100)).save(out, "PNG")
    return SimpleUploadedFile("photo.png", out.getvalue(), content_type="image/png")


@override_settings(STORAGES=STORAGES)
class ChatBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, role="student", first_name="Maria",
                                                last_name="Santos", email_verified=True)
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", first_name="Carlo",
                                              last_name="Reyes", email_verified=True, tutor_status="approved",
                                              hourly_rate=Decimal("150"))
        self.outsider = User.objects.create_user("juan", "juan@cit.edu", PW, role="student", first_name="Juan",
                                                 last_name="Cruz", email_verified=True)
        self.math = Subject.objects.create(name="Math")
        self.math.tutors.add(self.tutor)
        self.booking = self.make_booking(days=2, status=Booking.Status.CONFIRMED)
        self.conv = services.open_for_booking(self.booking)

    def make_booking(self, days, status, student=None):
        return Booking.objects.create(student=student or self.student, tutor=self.tutor, subject=self.math,
                                      date=timezone.localdate() + timedelta(days=days), start_time=time(10, 0),
                                      duration=60, status=status)

    def login(self, user):
        self.client.logout()
        self.client.force_login(user)

    def send(self, user, body="Hello", **extra):
        self.login(user)
        return self.client.post(reverse("chat_send", args=[self.conv.pk]), {"body": body, **extra}, **AJAX)


class OpeningTests(ChatBase):
    def test_confirming_a_booking_opens_the_chat(self):
        other = User.objects.create_user("lea", "lea@cit.edu", PW, role="student", email_verified=True)
        b = self.make_booking(days=3, status=Booking.Status.PENDING, student=other)
        self.assertIsNone(services.open_for_booking(b))
        self.login(other)
        r = self.client.get(reverse("chat_start", args=[b.pk]))
        self.assertRedirects(r, reverse("booking_detail", args=[b.pk]))
        self.login(self.tutor)
        self.client.post(reverse("booking_respond", args=[b.pk]), {"action": "confirm"})
        conv = Conversation.objects.get(student=other, tutor=self.tutor)
        self.login(other)
        self.assertRedirects(self.client.get(reverse("chat_start", args=[b.pk])), conv.get_absolute_url())

    def test_message_button_on_confirmed_bookings(self):
        self.login(self.student)
        self.assertContains(self.client.get(reverse("booking_list")), reverse("chat_start", args=[self.booking.pk]))
        self.assertContains(self.client.get(reverse("booking_detail", args=[self.booking.pk])),
                            reverse("chat_start", args=[self.booking.pk]))

    def test_outsiders_get_404(self):
        msg = services.send(self.conv, self.student, "Hi")
        self.login(self.outsider)
        for url in [reverse("chat_thread", args=[self.conv.pk]), reverse("chat_poll", args=[self.conv.pk]),
                    reverse("chat_image", args=[msg.pk]), reverse("chat_report", args=[self.conv.pk])]:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertEqual(self.client.post(reverse("chat_send", args=[self.conv.pk]), {"body": "x"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("chat_delete", args=[msg.pk])).status_code, 404)

    def test_staff_cannot_open_a_thread_directly(self):
        admin = User.objects.create_superuser("kel", "kel@gmail.com", PW)
        self.login(admin)
        self.assertEqual(self.client.get(reverse("chat_thread", args=[self.conv.pk])).status_code, 404)


class MessageTests(ChatBase):
    def test_send_and_notify_once_per_conversation(self):
        r = self.send(self.student, "Can we start with recursion?")
        self.assertEqual(r.json()["ok"], True)
        self.send(self.student, "And bring the past exam.")
        self.assertEqual(self.conv.messages.count(), 2)
        notes = Notification.objects.filter(user=self.tutor, link=self.conv.get_absolute_url())
        self.assertEqual(notes.count(), 1)
        self.assertEqual(notes.get().body, "And bring the past exam.")
        self.assertEqual(len(mail.outbox), 0)  # email waits 15 minutes

    def test_length_limit_and_empty_message(self):
        self.assertEqual(self.send(self.student, "x" * 2000).status_code, 200)
        r = self.send(self.student, "x" * 2001)
        self.assertEqual(r.status_code, 400)
        self.assertIn("2,000", r.json()["error"])
        self.assertEqual(self.send(self.student, "   ").status_code, 400)

    def test_text_is_escaped_and_links_open_outside(self):
        self.send(self.student, "<script>alert(1)</script> notes at https://example.com/notes\nline two")
        r = self.client.get(reverse("chat_thread", args=[self.conv.pk]))
        self.assertContains(r, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(r, "<script>alert(1)")
        self.assertContains(r, 'href="https://example.com/notes" rel="nofollow noopener noreferrer" target="_blank" class="ext"')
        self.assertContains(r, "<br>line two")

    def test_rate_limit_20_a_minute(self):
        for i in range(services.RATE_LIMIT):
            services.send(self.conv, self.student, f"m{i}")
        r = self.send(self.student, "one too many")
        self.assertEqual(r.status_code, 400)
        self.assertIn("too fast", r.json()["error"])
        Message.objects.update(created_at=timezone.now() - timedelta(minutes=2))
        self.assertEqual(self.send(self.student, "later").status_code, 200)

    def test_delete_within_five_minutes_only(self):
        mine = services.send(self.conv, self.student, "oops")
        self.login(self.tutor)
        self.assertEqual(self.client.post(reverse("chat_delete", args=[mine.pk]), **AJAX).status_code, 400)
        self.login(self.student)
        self.assertEqual(self.client.post(reverse("chat_delete", args=[mine.pk]), **AJAX).json(), {"ok": True})
        mine.refresh_from_db()
        self.assertTrue(mine.is_deleted)
        self.assertEqual(mine.body, "")
        old = services.send(self.conv, self.student, "too late")
        Message.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(minutes=6))
        r = self.client.post(reverse("chat_delete", args=[old.pk]), **AJAX)
        self.assertEqual(r.status_code, 400)
        self.assertIn("5 minutes", r.json()["error"])

    def test_poll_returns_new_messages_deletions_and_seen(self):
        first = services.send(self.conv, self.student, "first")
        self.login(self.tutor)
        url = reverse("chat_poll", args=[self.conv.pk])
        d = self.client.get(url, {"after": 0, "visible": 1}).json()
        self.assertIn("first", d["html"])
        self.assertEqual(d["last_id"], first.pk)
        self.assertTrue(d["writable"])
        self.assertEqual(self.client.get(url, {"after": first.pk}).json()["html"], "")
        services.delete(first, self.student)
        self.assertEqual(self.client.get(url, {"after": first.pk}).json()["deleted"], [first.pk])
        second = services.send(self.conv, self.student, "second")
        self.client.get(url, {"after": first.pk, "visible": 1})
        self.login(self.student)
        self.assertEqual(self.client.get(url, {"after": second.pk}).json()["seen_id"], second.pk)

    def test_unread_counts_and_badge(self):
        services.send(self.conv, self.student, "one")
        services.send(self.conv, self.student, "two")
        self.assertEqual(services.unread_total(self.tutor), 2)
        self.assertEqual(services.unread_total(self.student), 0)
        self.login(self.tutor)
        self.assertEqual(self.client.get(reverse("chat_unread")).json(), {"count": 2})
        r = self.client.get(reverse("dashboard"), follow=True)
        self.assertContains(r, 'data-chat-badge>2</span>')
        self.client.get(reverse("chat_thread", args=[self.conv.pk]))  # opening the thread reads it
        self.assertEqual(services.unread_total(self.tutor), 0)
        self.assertFalse(Notification.objects.filter(user=self.tutor, is_read=False).exists())

    def test_hidden_tab_poll_does_not_mark_read(self):
        services.send(self.conv, self.student, "one")
        self.login(self.tutor)
        self.client.get(reverse("chat_poll", args=[self.conv.pk]), {"after": 0, "visible": 0})
        self.assertEqual(services.unread_total(self.tutor), 1)


class ImageTests(ChatBase):
    def test_image_is_private_and_shown(self):
        r = self.send(self.student, "", image=png())
        self.assertEqual(r.status_code, 200)
        msg = self.conv.messages.get()
        self.assertTrue(msg.image.name.endswith(".webp"))
        self.assertEqual(self.client.get(reverse("chat_image", args=[msg.pk])).status_code, 200)
        self.login(self.tutor)
        self.assertEqual(self.client.get(reverse("chat_image", args=[msg.pk])).status_code, 200)
        self.assertContains(self.client.get(self.conv.get_absolute_url()), reverse("chat_image", args=[msg.pk]))
        self.login(self.outsider)
        self.assertEqual(self.client.get(reverse("chat_image", args=[msg.pk])).status_code, 404)

    def test_bad_images_rejected(self):
        gif = SimpleUploadedFile("a.gif", b"GIF89a....", content_type="image/gif")
        self.assertIn("JPG, PNG or WebP", self.send(self.student, "", image=gif).json()["error"])
        big = SimpleUploadedFile("big.png", b"0" * (5 * 1024 * 1024 + 1), content_type="image/png")
        self.assertIn("5 MB", self.send(self.student, "", image=big).json()["error"])
        fake = SimpleUploadedFile("fake.png", b"not an image", content_type="image/png")
        self.assertIn("readable image", self.send(self.student, "", image=fake).json()["error"])
        self.assertEqual(Message.objects.count(), 0)


class WritableTests(ChatBase):
    def setUp(self):
        super().setUp()
        self.booking.status = Booking.Status.COMPLETED
        self.booking.date = timezone.localdate() - timedelta(days=6)
        self.booking.save()

    def test_open_for_7_days_after_last_session(self):
        self.assertTrue(services.writable(self.conv, self.student)[0])
        self.booking.date = timezone.localdate() - timedelta(days=8)
        self.booking.save()
        ok, why = services.writable(self.conv, self.student)
        self.assertFalse(ok)
        self.assertIn("read-only", why)
        r = self.send(self.student, "still there?")
        self.assertEqual(r.status_code, 400)
        page = self.client.get(self.conv.get_absolute_url())
        self.assertContains(page, "read-only")
        self.assertNotContains(page, "data-chat-form")

    def test_new_confirmed_session_reopens(self):
        self.booking.date = timezone.localdate() - timedelta(days=30)
        self.booking.save()
        self.assertFalse(services.writable(self.conv, self.student)[0])
        self.make_booking(days=5, status=Booking.Status.CONFIRMED)
        self.assertTrue(services.writable(self.conv, self.student)[0])

    def test_restricted_accounts_cannot_write(self):
        self.tutor.suspended_until = timezone.now() + timedelta(days=3)
        self.tutor.save()
        self.assertFalse(services.writable(self.conv, self.student)[0])


class BlockTests(ChatBase):
    def test_block_stops_messages_and_bookings(self):
        self.login(self.student)
        self.client.post(reverse("chat_block", args=[self.conv.pk]))
        self.assertTrue(Block.objects.filter(blocker=self.student, blocked=self.tutor).exists())
        self.assertContains(self.client.get(self.conv.get_absolute_url()), "Unblock")
        self.assertEqual(self.send(self.tutor, "hello?").status_code, 400)
        self.assertEqual(self.send(self.student, "hello?").status_code, 400)
        self.login(self.student)
        r = self.client.get(reverse("booking_create", args=[self.tutor.pk]), follow=True)
        self.assertContains(r, "You can’t book this tutor.")
        self.client.post(reverse("chat_block", args=[self.conv.pk]), {"action": "unblock"})
        self.assertEqual(self.send(self.student, "sorry").status_code, 200)


class EmailTests(ChatBase):
    def test_one_email_after_15_minutes_unread(self):
        m1 = services.send(self.conv, self.student, "one")
        m2 = services.send(self.conv, self.student, "two")
        self.assertEqual(services.send_unread_emails(), 0)
        Message.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        self.assertEqual(services.send_unread_emails(), 1)
        self.assertEqual(mail.outbox[0].to, ["carlo@cit.edu"])
        self.assertIn("2 unread messages from Maria Santos", mail.outbox[0].subject)
        self.assertEqual(services.send_unread_emails(), 0)
        self.assertTrue(all(m.emailed for m in Message.objects.filter(pk__in=[m1.pk, m2.pk])))

    def test_read_messages_are_not_emailed(self):
        services.send(self.conv, self.student, "one")
        Message.objects.update(created_at=timezone.now() - timedelta(minutes=16))
        services.mark_read(self.conv, self.tutor)
        self.assertEqual(services.send_unread_emails(), 0)
        self.assertEqual(len(mail.outbox), 0)


class ReportTests(ChatBase):
    def test_report_from_chat_and_logged_staff_access(self):
        services.send(self.conv, self.tutor, "rude message")
        self.login(self.student)
        r = self.client.post(reverse("chat_report", args=[self.conv.pk]),
                             {"reason": "inappropriate", "description": "He sent me rude messages tonight."})
        report = Report.objects.get()
        self.assertRedirects(r, reverse("report_detail", args=[report.pk]))
        self.assertEqual((report.conversation, report.reported_user, report.booking), (self.conv, self.tutor, None))
        # A no-show can't be reported from a chat
        form = self.client.get(reverse("chat_report", args=[self.conv.pk])).context["form"]
        self.assertNotIn("tutor_no_show", [c[0] for c in form.fields["reason"].choices])

        staff = User.objects.create_user("mod", "mod@cit.edu", PW, is_staff=True)
        self.login(staff)
        page = self.client.get(reverse("staff:report", args=[report.pk]))
        self.assertContains(page, "permission")
        self.assertEqual(self.client.get(reverse("staff:report_chat", args=[report.pk])).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename="view_chats"))
        staff = User.objects.get(pk=staff.pk)
        self.login(staff)
        self.assertContains(self.client.get(reverse("staff:report", args=[report.pk])), "Read the conversation")
        self.assertFalse(StaffAction.objects.filter(kind=StaffAction.Kind.CHAT_VIEWED).exists())
        r = self.client.get(reverse("staff:report_chat", args=[report.pk]))
        self.assertContains(r, "rude message")
        log = StaffAction.objects.get(kind=StaffAction.Kind.CHAT_VIEWED)
        self.assertEqual((log.actor, log.report, log.target_user), (staff, report, self.tutor))
