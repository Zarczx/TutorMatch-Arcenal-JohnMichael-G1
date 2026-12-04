import shutil
import tempfile
from datetime import datetime, time, timedelta
from io import BytesIO
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import User
from core.models import SiteSettings
from directory.models import Subject

from . import policy
from .models import Booking, Notification, Report, RescheduleRequest

PW = "Tut0rMatch#2026"
TMP = tempfile.mkdtemp()
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP}},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP + "/p"}},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


@override_settings(STORAGES=STORAGES)
class PolicyBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        cache.clear()  # SiteSettings is cached; start every test from the defaults
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, role="student", first_name="Maria",
                                                last_name="Santos", email_verified=True)
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", tutor_status="approved", first_name="Carlo",
                                              last_name="Reyes", email_verified=True)
        self.outsider = User.objects.create_user("juan", "juan@cit.edu", PW, role="student", email_verified=True)
        self.math = Subject.objects.create(name="Math")
        self.math.tutors.add(self.tutor)

    def login(self, user):
        self.client.force_login(user)

    def booking(self, hours_from_now=48, status="confirmed", **over):
        start = timezone.localtime() + timedelta(hours=hours_from_now)
        start = start.replace(second=0, microsecond=0)
        f = dict(student=self.student, tutor=self.tutor, subject=self.math, date=start.date(),
                 start_time=start.time(), duration=60, status=status)
        f.update(over)
        return Booking.objects.create(**f)


class CancellationWindowTests(PolicyBase):
    def test_window_edges(self):
        b = self.booking(hours_from_now=30)
        cut = policy.cutoff(b)
        self.assertEqual(b.starts_at - cut, timedelta(hours=12))
        self.assertTrue(policy.can_cancel_freely(b, now=cut - timedelta(seconds=1)))   # before the window
        self.assertFalse(policy.can_cancel_freely(b, now=cut))                         # exactly at it
        self.assertTrue(policy.in_late_window(b, now=cut))
        self.assertTrue(policy.in_late_window(b, now=b.starts_at - timedelta(minutes=1)))
        self.assertFalse(policy.in_late_window(b, now=b.starts_at))                    # session has started

    def test_window_comes_from_site_settings(self):
        s = SiteSettings.load()
        s.cancellation_window_hours = 2
        s.save()
        b = self.booking(hours_from_now=5)
        self.assertTrue(policy.can_cancel_freely(b))
        self.assertIn("2 hours", policy.window_note())

    def test_free_cancel_outside_window_by_either_side(self):
        for who in (self.student, self.tutor):
            b = self.booking(hours_from_now=48 + (who == self.tutor) * 3)
            self.login(who)
            self.client.post(reverse("booking_cancel", args=[b.pk]), {"reason": "Exams moved"})
            b.refresh_from_db()
            self.assertEqual((b.status, b.is_late_cancellation, b.cancelled_by), ("cancelled", False, who))
            self.assertTrue(Notification.objects.filter(user=b.other_party(who), title="Session cancelled").exists())

    def test_normal_cancel_refused_inside_window(self):
        b = self.booking(hours_from_now=5)
        self.login(self.student)
        r = self.client.post(reverse("booking_cancel", args=[b.pk]))
        b.refresh_from_db()
        self.assertEqual(b.status, "confirmed")
        detail = self.client.get(reverse("booking_detail", args=[b.pk]))
        self.assertContains(detail, "Sessions can’t be cancelled less than 12 hours before they start.")
        self.assertContains(detail, "Can’t make it?")

    def test_pending_can_always_be_withdrawn(self):
        b = self.booking(hours_from_now=2, status="pending")
        self.login(self.student)
        self.client.post(reverse("booking_cancel", args=[b.pk]))
        b.refresh_from_db()
        self.assertEqual(b.status, "cancelled")
        self.assertFalse(b.is_late_cancellation)

    def test_outsider_cannot_see_or_cancel(self):
        b = self.booking()
        self.login(self.outsider)
        self.assertEqual(self.client.get(reverse("booking_detail", args=[b.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("booking_cancel", args=[b.pk])).status_code, 404)


class LateCancellationTests(PolicyBase):
    def test_late_cancel_needs_reason_notifies_and_counts(self):
        b = self.booking(hours_from_now=3)
        self.login(self.tutor)
        url = reverse("booking_late_cancel", args=[b.pk])
        self.assertContains(self.client.post(url, {"reason": ""}), "This field is required")
        mail.outbox.clear()
        self.client.post(url, {"reason": "Family emergency, sorry"})
        b.refresh_from_db()
        self.assertEqual((b.status, b.is_late_cancellation, b.cancelled_by), ("cancelled", True, self.tutor))
        self.assertTrue(Notification.objects.filter(user=self.student, title__startswith="Late cancellation").exists())
        self.assertEqual(mail.outbox[0].to, ["maria@cit.edu"])
        self.assertEqual(policy.strike_counts(self.tutor)["late"], 1)
        self.assertEqual(policy.strike_counts(self.student)["late"], 0)

    def test_late_cancel_not_allowed_outside_window(self):
        b = self.booking(hours_from_now=48)
        self.login(self.student)
        self.client.post(reverse("booking_late_cancel", args=[b.pk]), {"reason": "Changed my mind"})
        b.refresh_from_db()
        self.assertEqual(b.status, "confirmed")

    def test_threshold_flags_user(self):
        self.login(self.student)
        for i in range(3):
            b = self.booking(hours_from_now=2 + i)
            self.client.post(reverse("booking_late_cancel", args=[b.pk]), {"reason": "Sorry, can't come"})
            self.student.refresh_from_db()
            self.assertEqual(bool(self.student.flagged_at), i == 2)
        self.assertIn("3 late cancellations", self.student.flag_reason)

    def test_old_strikes_expire(self):
        b = self.booking(hours_from_now=2)
        Booking.objects.filter(pk=b.pk).update(status="cancelled", cancelled_by=self.student, is_late_cancellation=True,
                                               cancelled_at=timezone.now() - timedelta(days=61))
        self.assertEqual(policy.strike_counts(self.student)["late"], 0)


class RescheduleTests(PolicyBase):
    def test_propose_and_accept(self):
        b = self.booking(hours_from_now=72)
        new_day = b.date + timedelta(days=1)
        self.login(self.student)
        self.client.post(reverse("reschedule_create", args=[b.pk]), {"date": new_day.isoformat(), "start_time": "10:00"})
        r = RescheduleRequest.objects.get()
        b.refresh_from_db()
        self.assertEqual(b.date, r.old_date)  # unchanged until accepted
        self.client.post(reverse("reschedule_respond", args=[r.pk]), {"action": "accept"})  # proposer can't accept
        self.assertEqual(RescheduleRequest.objects.get().status, "pending")
        self.login(self.tutor)
        self.client.post(reverse("reschedule_respond", args=[r.pk]), {"action": "accept"})
        b.refresh_from_db()
        self.assertEqual((b.date, b.start_time), (new_day, time(10)))
        self.assertTrue(Notification.objects.filter(user=self.student, title="New time accepted").exists())

    def test_no_moves_inside_window(self):
        b = self.booking(hours_from_now=4)
        self.login(self.student)
        self.client.post(reverse("reschedule_create", args=[b.pk]),
                         {"date": (b.date + timedelta(days=2)).isoformat(), "start_time": "10:00"})
        self.assertFalse(RescheduleRequest.objects.exists())


class BookingPolicyCheckboxTests(PolicyBase):
    def test_checkbox_required_and_policy_shown(self):
        self.login(self.student)
        url = reverse("booking_create", args=[self.tutor.pk])
        self.assertContains(self.client.get(url), "Free cancellation until 12 hours before the session")
        day = (timezone.localdate() + timedelta(days=3)).isoformat()
        data = {"subject": self.math.pk, "date": day, "start_time": "10:00", "duration": 60}
        self.assertContains(self.client.post(url, data), "cancellation policy")
        self.assertFalse(Booking.objects.exists())
        self.client.post(url, dict(data, accept_policy="on"))
        self.assertEqual(Booking.objects.count(), 1)


def png():
    buf = BytesIO()
    Image.new("RGB", (40, 30), "red").save(buf, "PNG")
    return SimpleUploadedFile("shot.png", buf.getvalue(), content_type="image/png")


class ReportTests(PolicyBase):
    def report(self, user, booking, reason, **extra):
        self.login(user)
        data = {"reason": reason, "description": "Waited 30 minutes at the library and nobody came."}
        data.update(extra)
        return self.client.post(reverse("report_create", args=[booking.pk]), data)

    def test_only_from_start_time(self):
        b = self.booking(hours_from_now=2)
        self.report(self.student, b, "tutor_no_show")
        self.assertFalse(Report.objects.exists())

    def test_cannot_report_own_no_show_side(self):
        b = self.booking(hours_from_now=-2)
        self.report(self.student, b, "student_no_show")
        self.assertFalse(Report.objects.exists())

    def test_no_show_confirm_flow(self):
        b = self.booking(hours_from_now=-2)
        self.report(self.student, b, "tutor_no_show", screenshot=png())
        rep = Report.objects.get()
        self.assertEqual((rep.reported_user, rep.status), (self.tutor, "received"))
        self.assertTrue(rep.screenshot.name.endswith(".webp"))
        self.assertTrue(Notification.objects.filter(user=self.student, title="Report received").exists())
        self.assertTrue(Notification.objects.filter(user=self.tutor, title__startswith="Please respond").exists())
        self.login(self.tutor)
        self.assertNotContains(self.client.get(reverse("report_detail", args=[rep.pk])), "Screenshot attached")
        self.client.post(reverse("report_respond", args=[rep.pk]), {"answer": "confirmed"})
        rep.refresh_from_db()
        self.assertTrue(rep.no_show_confirmed)
        self.assertEqual(rep.status, "resolved")
        self.assertEqual(policy.strike_counts(self.tutor)["no_shows"], 1)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Report resolved").exists())

    def test_no_show_dispute_and_deadline(self):
        b = self.booking(hours_from_now=-3)
        self.report(self.tutor, b, "student_no_show")
        rep = Report.objects.get()
        self.login(self.student)
        self.client.post(reverse("report_respond", args=[rep.pk]), {"answer": "disputed", "note": "I was there at 2"})
        rep.refresh_from_db()
        self.assertEqual((rep.response, rep.status, rep.no_show_confirmed), ("disputed", "received", False))
        self.assertEqual(policy.strike_counts(self.student)["no_shows"], 0)

        b2 = self.booking(hours_from_now=-5)
        self.report(self.tutor, b2, "student_no_show")
        rep2 = Report.objects.latest("pk")
        Report.objects.filter(pk=rep2.pk).update(response_due=timezone.now() - timedelta(minutes=1))
        self.login(self.student)
        self.client.post(reverse("report_respond", args=[rep2.pk]), {"answer": "confirmed"})
        rep2.refresh_from_db()
        self.assertEqual(rep2.response, "")  # too late; goes to staff as-is
        self.assertTrue(rep2.response_expired)

    def test_no_show_strikes_flag(self):
        for i in range(3):
            b = self.booking(hours_from_now=-2 - i * 3)
            self.report(self.student, b, "tutor_no_show")
            self.login(self.tutor)
            self.client.post(reverse("report_respond", args=[Report.objects.latest("pk").pk]), {"answer": "confirmed"})
        self.tutor.refresh_from_db()
        self.assertIsNotNone(self.tutor.flagged_at)
        self.assertIn("no-shows", self.tutor.flag_reason)

    def test_screenshot_is_private(self):
        b = self.booking(hours_from_now=-2)
        self.report(self.student, b, "other", screenshot=png())
        rep = Report.objects.get()
        url = reverse("report_file", args=[rep.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.login(self.outsider)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("report_detail", args=[rep.pk])).status_code, 404)

    def test_bad_screenshot_rejected(self):
        b = self.booking(hours_from_now=-2)
        r = self.report(self.student, b, "other", screenshot=SimpleUploadedFile("x.png", b"not an image", content_type="image/png"))
        self.assertContains(r, "readable image")
        self.assertFalse(Report.objects.exists())
