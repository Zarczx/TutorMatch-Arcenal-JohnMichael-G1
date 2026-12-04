import shutil
import tempfile
from datetime import time, timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import TutorProof, User
from bookings.models import Booking, Notification, Report
from directory.models import Subject

from .models import StaffAction

PW = "Tut0rMatch#2026"
TMP = tempfile.mkdtemp()
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP}},
            "private": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": TMP + "/p"}},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}
STAFF_URLS = ["overview", "tutors", "subjects", "settings", "reports", "users", "bookings", "audit"]


@override_settings(STORAGES=STORAGES)
class StaffBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_superuser("kel", "kel@gmail.com", PW, first_name="Kel")
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, role="student", first_name="Maria",
                                                last_name="Santos", email_verified=True)
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", first_name="Carlo",
                                              last_name="Reyes", email_verified=True, tutor_status="approved",
                                              hourly_rate=Decimal("150"))
        self.newbie = User.objects.create_user("ana", "ana@cit.edu", PW, role="tutor", first_name="Ana", last_name="Lim",
                                               email_verified=True, hourly_rate=Decimal("120"))
        self.math = Subject.objects.create(name="Math")
        self.math.tutors.add(self.tutor, self.newbie)


class AccessTests(StaffBase):
    def test_non_staff_get_404_and_anonymous_go_to_login(self):
        for name in STAFF_URLS:
            url = reverse(f"staff:{name}")
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.client.force_login(self.student)
            self.assertEqual(self.client.get(url).status_code, 404, url)
            self.client.logout()
        self.client.force_login(self.admin)
        for name in STAFF_URLS:
            self.assertEqual(self.client.get(reverse(f"staff:{name}")).status_code, 200, name)

    def test_sidebar_link_only_for_staff(self):
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("student_dashboard")), "Staff dashboard")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("notifications")), "Staff dashboard")

    def test_staff_needs_permission_per_action(self):
        mod = User.objects.create_user("mod", "mod@cit.edu", PW, is_staff=True)
        self.client.force_login(mod)
        url = reverse("staff:tutor", args=[self.newbie.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {"action": "approve"}).status_code, 403)
        mod.user_permissions.add(Permission.objects.get(codename="review_tutors"))
        mod = User.objects.get(pk=mod.pk)
        self.client.force_login(mod)
        self.client.post(url, {"action": "approve"})
        self.newbie.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "approved")


class TutorApprovalTests(StaffBase):
    def test_new_tutor_starts_pending_and_hidden(self):
        r = self.client.post(reverse("register"), dict(first_name="Ben", last_name="Tan", username="ben", email="ben@cit.edu",
                                                       role="tutor", password1=PW, password2=PW))
        self.assertEqual(User.objects.get(username="ben").tutor_status, "pending_review")
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("tutor_list")), "Ana")
        self.assertEqual(self.client.get(reverse("booking_create", args=[self.newbie.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("tutor_detail", args=[self.newbie.pk])).status_code, 404)
        self.client.force_login(self.newbie)
        self.assertContains(self.client.get(reverse("tutor_dashboard")), "Your tutor profile is under review")
        self.assertEqual(self.client.get(reverse("tutor_detail", args=[self.newbie.pk])).status_code, 200)

    def test_approve_notifies_and_shows_badge(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("staff:tutor", args=[self.newbie.pk]), {"action": "approve"})
        self.newbie.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "approved")
        self.assertTrue(Notification.objects.filter(user=self.newbie, title="Your tutor profile is approved").exists())
        self.assertEqual(mail.outbox[-1].to, ["ana@cit.edu"])
        self.assertTrue(StaffAction.objects.filter(kind="tutor_approved", target_user=self.newbie, actor=self.admin).exists())
        self.client.force_login(self.student)
        page = self.client.get(reverse("tutor_list"))
        self.assertContains(page, "Ana")
        self.assertContains(page, "Verified by TutorMatch staff")

    def test_changes_need_reason_then_resubmit(self):
        self.client.force_login(self.admin)
        url = reverse("staff:tutor", args=[self.newbie.pk])
        self.client.post(url, {"action": "changes", "note": ""})
        self.newbie.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "pending_review")
        self.client.post(url, {"action": "changes", "note": "Please upload your latest grade slip."})
        self.newbie.refresh_from_db()
        self.assertEqual((self.newbie.tutor_status, self.newbie.tutor_status_reason),
                         ("changes_requested", "Please upload your latest grade slip."))
        self.client.force_login(self.newbie)
        self.assertContains(self.client.get(reverse("tutor_dashboard")), "Please upload your latest grade slip.")
        self.client.post(reverse("tutor_verification"), {"action": "submit"})
        self.newbie.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "changes_requested")  # needs proof first
        pdf = SimpleUploadedFile("grades.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        self.client.post(reverse("tutor_verification"), {"action": "upload", "file": pdf})
        self.client.post(reverse("tutor_verification"), {"action": "submit"})
        self.newbie.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "pending_review")

    def test_reject_and_revoke(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("staff:tutor", args=[self.newbie.pk]), {"action": "reject", "note": "Not a CIT-U student."})
        self.client.post(reverse("staff:tutor", args=[self.tutor.pk]), {"action": "revoke", "note": "Repeated no-shows."})
        self.newbie.refresh_from_db()
        self.tutor.refresh_from_db()
        self.assertEqual(self.newbie.tutor_status, "rejected")
        self.assertEqual(self.tutor.tutor_status, "revoked")
        self.client.logout()
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("tutor_list")), "Carlo Reyes")

    def test_proof_files_are_private(self):
        self.client.force_login(self.newbie)
        self.client.post(reverse("tutor_verification"),
                         {"action": "upload", "file": SimpleUploadedFile("g.pdf", b"%PDF-1.4 x", content_type="application/pdf")})
        self.assertContains(self.client.post(reverse("tutor_verification"), {
            "action": "upload", "file": SimpleUploadedFile("g.exe", b"MZ", content_type="application/x-msdownload")}),
            "Upload a PDF")
        proof = TutorProof.objects.get()
        url = reverse("proof_file", args=[proof.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)


class SubjectTests(StaffBase):
    def test_add_rename_archive(self):
        self.client.force_login(self.admin)
        url = reverse("staff:subjects")
        self.client.post(url, {"form": "add", "add-name": "Programming 1", "add-code": "csit 221"})
        prog = Subject.objects.get(name="Programming 1")
        self.assertEqual(prog.code, "CSIT 221")
        self.client.post(url, {"form": "edit", "pk": prog.pk, f"s{prog.pk}-name": "Programming 1 (Java)", f"s{prog.pk}-code": "CSIT 221"})
        prog.refresh_from_db()
        self.assertEqual(prog.name, "Programming 1 (Java)")
        self.client.post(url, {"form": "archive", "pk": self.math.pk})
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("tutor_list")), f'value="{self.math.pk}"')
        self.client.force_login(self.tutor)
        self.assertNotContains(self.client.get(reverse("my_subjects")), "Math")

    def test_merge_moves_links_and_bookings(self):
        prog1 = Subject.objects.create(name="Prog 1")
        prog1.tutors.add(self.tutor)
        b = Booking.objects.create(student=self.student, tutor=self.tutor, subject=prog1,
                                   date=timezone.localdate() + timedelta(days=2), start_time=time(10))
        self.client.force_login(self.admin)
        self.client.post(reverse("staff:subjects"), {"form": "merge", "merge-source": prog1.pk, "merge-target": self.math.pk})
        self.assertFalse(Subject.objects.filter(pk=prog1.pk).exists())
        b.refresh_from_db()
        self.assertEqual(b.subject, self.math)
        self.assertIn(self.tutor, self.math.tutors.all())
        self.assertTrue(StaffAction.objects.filter(kind="subject_merged").exists())


class SettingsTests(StaffBase):
    def test_lower_max_flags_but_does_not_change_rates(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("staff:settings"), {"min_hourly_rate": "0", "max_hourly_rate": "130",
                                                     "cancellation_window_hours": 12, "strike_threshold": 3, "strike_window_days": 60})
        self.tutor.refresh_from_db()
        self.assertEqual(self.tutor.hourly_rate, Decimal("150"))
        self.assertIsNotNone(self.tutor.flagged_at)
        self.assertIn("above the new maximum", self.tutor.flag_reason)
        self.assertTrue(Notification.objects.filter(user=self.tutor, title="Please update your hourly rate").exists())
        self.newbie.refresh_from_db()
        self.assertIsNone(self.newbie.flagged_at)
        # the profile form and model validation use the new limit
        self.client.force_login(self.tutor)
        r = self.client.post(reverse("profile_edit"), {"first_name": "Carlo", "last_name": "Reyes", "email": "carlo@cit.edu",
                                                       "hourly_rate": "140"})
        self.assertContains(r, "more than ₱130")
        self.tutor.hourly_rate = Decimal("500")
        with self.assertRaises(ValidationError):
            self.tutor.full_clean()

    def test_min_above_max_rejected(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("staff:settings"), {"min_hourly_rate": "500", "max_hourly_rate": "100",
                                                         "cancellation_window_hours": 12, "strike_threshold": 3, "strike_window_days": 60})
        self.assertContains(r, "can’t be above the maximum")


class ReportAndUserActionTests(StaffBase):
    def make_report(self):
        b = Booking.objects.create(student=self.student, tutor=self.tutor, subject=self.math, status="confirmed",
                                   date=timezone.localdate() - timedelta(days=1), start_time=time(10))
        return Report.objects.create(reporter=self.student, reported_user=self.tutor, booking=b, reason="tutor_no_show",
                                     description="Nobody came to the library.", response_due=timezone.now() - timedelta(hours=1))

    def test_review_then_suspend(self):
        rep = self.make_report()
        self.client.force_login(self.admin)
        url = reverse("staff:report", args=[rep.pk])
        self.assertContains(self.client.get(url), "No reply by the deadline")
        self.client.post(url, {"start_review": "1"})
        rep.refresh_from_db()
        self.assertEqual(rep.status, "under_review")
        self.assertTrue(Notification.objects.filter(user=self.student, title="Report under review").exists())
        self.client.post(url, {"action": "suspend", "note": "Second no-show this month.", "confirm_no_show": "on"})
        rep.refresh_from_db()
        self.assertEqual(rep.status, "under_review")  # days missing
        self.client.post(url, {"action": "suspend", "days": 3, "note": "Second no-show this month.", "confirm_no_show": "on"})
        rep.refresh_from_db()
        self.tutor.refresh_from_db()
        self.assertEqual((rep.status, rep.resolution, rep.no_show_confirmed), ("resolved", "suspended", True))
        self.assertTrue(self.tutor.is_suspended)
        self.assertTrue(Notification.objects.filter(user=self.student, title="Report resolved").exists())
        self.assertEqual(StaffAction.objects.filter(report=rep).count(), 3)  # review, no-show, suspension
        # the suspended tutor sees why and can't use the app
        self.client.force_login(self.tutor)
        self.assertRedirects(self.client.get(reverse("booking_list")), reverse("account_restricted"))
        self.assertContains(self.client.get(reverse("account_restricted")), "Second no-show this month.")
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("tutor_list")), "Carlo Reyes")
        self.assertEqual(self.client.get(reverse("booking_create", args=[self.tutor.pk])).status_code, 404)

    def test_suspension_ends_by_itself(self):
        self.tutor.suspended_until = timezone.now() - timedelta(minutes=1)
        self.tutor.save()
        self.client.force_login(self.tutor)
        self.assertEqual(self.client.get(reverse("booking_list")).status_code, 200)

    def test_ban_reinstate_and_warn_from_user_page(self):
        self.client.force_login(self.admin)
        url = reverse("staff:user", args=[self.student.pk])
        self.client.post(url, {"action": "ban", "note": "Harassment in chat."})
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_banned)
        self.client.post(url, {"action": "reinstate", "note": "Appeal accepted."})
        self.client.post(url, {"action": "warn", "note": "Please be on time."})
        self.student.refresh_from_db()
        self.assertFalse(self.student.is_restricted)
        self.assertTrue(Notification.objects.filter(user=self.student, title="A warning from TutorMatch staff").exists())
        self.assertEqual(list(StaffAction.objects.filter(target_user=self.student).values_list("kind", flat=True)),
                         ["user_warned", "user_reinstated", "user_banned"])
        self.assertContains(self.client.get(url), "Appeal accepted.")

    def test_staff_cannot_act_on_themselves(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse("staff:user", args=[self.admin.pk]),
                                          {"action": "ban", "note": "oops oops"}).status_code, 403)

    def test_user_search(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("staff:users"), {"q": "santos"})
        self.assertContains(r, "Maria Santos")
        self.assertNotContains(r, "Carlo Reyes")
