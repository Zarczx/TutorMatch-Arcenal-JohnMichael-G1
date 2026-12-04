from datetime import date, time, timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking
from directory.models import Subject

from . import verification
from .models import User
from .validators import email_domain_allowed

PW = "Tut0rMatch#2026"


class DomainRuleTests(TestCase):
    def test_allowed_and_rejected_domains(self):
        for ok in ("maria@cit.edu", "  Maria.Santos@CIT.EDU ", "a.b+c@cit.edu"):
            self.assertTrue(email_domain_allowed(ok), ok)
        for bad in ("maria@cit.edu.ph", "maria@xcit.edu", "cit.edu@gmail.com", "maria@mail.cit.edu",
                    "maria@gmail.com", "maria@cit.edu@gmail.com", "@cit.edu", "maria", ""):
            self.assertFalse(email_domain_allowed(bad), bad)

    @override_settings(ALLOWED_EMAIL_DOMAINS=["example.edu"])
    def test_domain_is_a_setting(self):
        self.assertTrue(email_domain_allowed("x@example.edu"))
        self.assertFalse(email_domain_allowed("x@cit.edu"))

    def test_register_rejects_other_domains(self):
        r = self.client.post(reverse("register"), dict(first_name="A", last_name="B", username="ab", email="ab@cit.edu.ph",
                                                       role="student", password1=PW, password2=PW))
        self.assertContains(r, "Use your CIT-U email (name@cit.edu).")
        self.assertFalse(User.objects.filter(username="ab").exists())


class VerificationFlowTests(TestCase):
    def register(self, **over):
        data = dict(first_name="Ana", last_name="Lim", username="ana", email=" Ana@CIT.edu ", role="student",
                    password1=PW, password2=PW)
        data.update(over)
        return self.client.post(reverse("register"), data)

    def link_from_mail(self, n=-1):
        body = mail.outbox[n].body
        return body[body.index("http"):].split()[0].replace("http://testserver", "")

    def test_signup_sends_link_and_gates_the_app(self):
        self.assertRedirects(self.register(), reverse("verify_email"))
        u = User.objects.get(username="ana")
        self.assertEqual(u.email, "ana@cit.edu")
        self.assertFalse(u.email_verified)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ana@cit.edu"])
        for name in ("dashboard", "tutor_list", "booking_list", "profile"):
            self.assertRedirects(self.client.get(reverse(name)), reverse("verify_email"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("verify_email")), "ana@cit.edu")

    def test_link_verifies_once(self):
        self.register()
        link = self.link_from_mail()
        self.assertRedirects(self.client.get(link), reverse("dashboard"), fetch_redirect_response=False)
        self.assertTrue(User.objects.get(username="ana").email_verified)
        r = self.client.get(link)  # reused link
        self.assertEqual(r.status_code, 400)
        self.assertContains(r, "already been used", status_code=400)

    def test_expired_link(self):
        self.register()
        link = self.link_from_mail()
        later = timezone.now().timestamp() + 24 * 3600 + 5
        with mock.patch("django.core.signing.time.time", return_value=later):
            r = self.client.get(link)
        self.assertContains(r, "expired", status_code=400)
        self.assertFalse(User.objects.get(username="ana").email_verified)

    def test_tampered_link(self):
        self.register()
        self.assertEqual(self.client.get(self.link_from_mail()[:-3] + "xyz/").status_code, 400)

    def test_resend_rate_limit_and_old_link_dies(self):
        self.register()
        first = self.link_from_mail()
        self.client.post(reverse("verify_resend"))
        self.assertEqual(len(mail.outbox), 1)  # too soon
        u = User.objects.get(username="ana")
        for i in range(10):
            User.objects.filter(pk=u.pk).update(verify_sent_at=timezone.now() - timedelta(minutes=2))
            self.client.post(reverse("verify_resend"))
        self.assertEqual(len(mail.outbox), 5)  # 5 per hour in total
        self.assertEqual(self.client.get(first).status_code, 400)  # only the newest link works
        self.client.get(self.link_from_mail())
        self.assertTrue(User.objects.get(username="ana").email_verified)

    def test_change_address_on_check_email_page(self):
        self.register()
        User.objects.filter(username="ana").update(verify_sent_at=timezone.now() - timedelta(minutes=2))
        r = self.client.post(reverse("verify_change"), {"email": "ana@gmail.com"})
        self.assertContains(r, "Use your CIT-U email")
        self.client.post(reverse("verify_change"), {"email": "ana.lim@cit.edu"})
        self.assertEqual(User.objects.get(username="ana").email, "ana.lim@cit.edu")
        self.client.get(self.link_from_mail())
        self.assertTrue(User.objects.get(username="ana").email_verified)

    def test_unverified_student_cannot_book(self):
        tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", tutor_status="approved", email_verified=True)
        math = Subject.objects.create(name="Math")
        math.tutors.add(tutor)
        User.objects.create_user("maria", "maria@cit.edu", PW, role="student")
        self.client.login(username="maria", password=PW)
        day = timezone.localdate() + timedelta(days=3)
        r = self.client.post(reverse("booking_create", args=[tutor.pk]),
                             {"subject": math.pk, "date": day, "start_time": "10:00", "duration": 60, "accept_policy": "on"})
        self.assertRedirects(r, reverse("verify_email"), fetch_redirect_response=False)
        self.assertFalse(Booking.objects.exists())

    def test_unverified_tutor_hidden_and_unbookable(self):
        tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", tutor_status="approved", first_name="Zed")
        Subject.objects.create(name="Math").tutors.add(tutor)
        User.objects.create_user("maria", "maria@cit.edu", PW, role="student", email_verified=True)
        self.client.login(username="maria", password=PW)
        self.assertNotContains(self.client.get(reverse("tutor_list")), "Zed")
        self.assertEqual(self.client.get(reverse("tutor_detail", args=[tutor.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("booking_create", args=[tutor.pk])).status_code, 404)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    def test_switch_off_shows_unconfirmed_approved_tutors(self):
        tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, role="tutor", tutor_status="approved", first_name="Zed")
        Subject.objects.create(name="Math").tutors.add(tutor)
        User.objects.create_user("maria", "maria@cit.edu", PW, role="student")
        self.client.login(username="maria", password=PW)
        self.assertContains(self.client.get(reverse("tutor_list")), "Zed")
        self.assertEqual(self.client.get(reverse("booking_create", args=[tutor.pk])).status_code, 200)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    def test_switch_off(self):
        self.register()
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("student_dashboard"))


class ProfileEmailChangeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("maria", "maria@cit.edu", PW, role="student", first_name="Maria",
                                             last_name="Santos", email_verified=True)
        self.client.login(username="maria", password=PW)

    def post(self, email):
        return self.client.post(reverse("profile_edit"), {"first_name": "Maria", "last_name": "Santos", "email": email})

    def test_new_address_must_be_confirmed_first(self):
        self.assertContains(self.post("maria@yahoo.com"), "Use your CIT-U email")
        self.post("maria.s@cit.edu")
        u = User.objects.get(pk=self.user.pk)
        self.assertEqual(u.email, "maria@cit.edu")  # unchanged until confirmed
        self.assertEqual(u.pending_email, "maria.s@cit.edu")
        self.assertEqual(mail.outbox[-1].to, ["maria.s@cit.edu"])
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)  # still usable meanwhile
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("student_dashboard"))
        body = mail.outbox[-1].body
        self.client.get(body[body.index("http"):].split()[0].replace("http://testserver", ""))
        u.refresh_from_db()
        self.assertEqual((u.email, u.pending_email, u.email_verified), ("maria.s@cit.edu", "", True))

    def test_staff_exempt_from_domain_rule(self):
        User.objects.filter(pk=self.user.pk).update(is_staff=True)
        self.post("admin@gmail.com")
        self.assertEqual(User.objects.get(pk=self.user.pk).email, "admin@gmail.com")
        self.assertEqual(len(mail.outbox), 0)
