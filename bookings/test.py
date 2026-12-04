from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from directory.models import Subject

from .models import Booking

PW = "Tut0rMatch#2026"


class BookingTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student", first_name="Maria", last_name="Santos")
        self.other = User.objects.create_user("juan", "juan@cit.edu", PW, email_verified=True, role="student", first_name="Juan", last_name="Cruz")
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Carlo", last_name="Reyes")
        self.tutor2 = User.objects.create_user("ana", "ana@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Ana", last_name="Lim")
        self.math = Subject.objects.create(name="Math")
        self.art = Subject.objects.create(name="Art")
        self.math.tutors.add(self.tutor)
        self.day = timezone.localdate() + timedelta(days=3)

    def data(self, **over):
        d = dict(subject=self.math.pk, date=self.day.isoformat(), start_time="10:00", duration=60, notes="Help", accept_policy="on")
        d.update(over)
        return d

    def make(self, **over):
        f = dict(student=self.student, tutor=self.tutor, subject=self.math, date=self.day,
                 start_time="10:00", duration=60)
        f.update(over)
        return Booking.objects.create(**f)

    def book(self, **over):
        self.client.login(username="maria", password=PW)
        return self.client.post(reverse("booking_create", args=[self.tutor.pk]), self.data(**over))

    # valid input
    def test_create_booking_valid(self):
        self.assertRedirects(self.book(), reverse("booking_list"))
        b = Booking.objects.get()
        self.assertEqual((b.student, b.tutor, b.status), (self.student, self.tutor, "pending"))

    # invalid input
    def test_create_booking_past_date_rejected(self):
        r = self.book(date=(timezone.localdate() - timedelta(days=1)).isoformat())
        self.assertContains(r, "can’t be in the past")
        self.assertEqual(Booking.objects.count(), 0)

    def test_create_booking_outside_hours_rejected(self):
        self.assertContains(self.book(start_time="22:00"), "7:00 AM and 8:00 PM")
        self.assertEqual(Booking.objects.count(), 0)

    def test_subject_tutor_does_not_teach_rejected(self):
        r = self.book(subject=self.art.pk)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)

    # business rules
    def test_cannot_book_over_confirmed_tutor_session(self):
        self.make(student=self.other, status="confirmed")
        self.assertContains(self.book(start_time="10:30"), "already has a confirmed session")
        self.assertEqual(Booking.objects.filter(student=self.student).count(), 0)

    def test_student_cannot_double_book(self):
        self.make(tutor=self.tutor2, subject=self.art)
        self.assertContains(self.book(), "already have a booking")

    # login required
    def test_booking_list_requires_login(self):
        r = self.client.get(reverse("booking_list"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r.url)

    def test_booking_create_requires_login(self):
        r = self.client.post(reverse("booking_create", args=[self.tutor.pk]), self.data())
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Booking.objects.count(), 0)

    # blocked access to another user's record
    def test_cannot_edit_other_students_booking(self):
        b = self.make()
        self.client.login(username="juan", password=PW)
        self.assertEqual(self.client.get(reverse("booking_update", args=[b.pk])).status_code, 404)

    def test_cannot_delete_other_students_booking(self):
        b = self.make()
        self.client.login(username="juan", password=PW)
        self.assertEqual(self.client.post(reverse("booking_delete", args=[b.pk])).status_code, 404)
        self.assertTrue(Booking.objects.filter(pk=b.pk).exists())

    def test_other_tutor_cannot_confirm_booking(self):
        b = self.make()
        self.client.login(username="ana", password=PW)
        self.assertEqual(self.client.post(reverse("booking_respond", args=[b.pk]), {"action": "confirm"}).status_code, 404)
        b.refresh_from_db()
        self.assertEqual(b.status, "pending")

    # role checks
    def test_tutor_cannot_open_booking_form(self):
        self.client.login(username="carlo", password=PW)
        self.assertEqual(self.client.get(reverse("booking_create", args=[self.tutor.pk])).status_code, 403)

    # POST only and confirmation
    def test_cancel_and_respond_reject_get(self):
        b = self.make()
        self.client.login(username="maria", password=PW)
        self.assertEqual(self.client.get(reverse("booking_cancel", args=[b.pk])).status_code, 405)
        self.client.login(username="carlo", password=PW)
        self.assertEqual(self.client.get(reverse("booking_respond", args=[b.pk])).status_code, 405)

    def test_delete_get_shows_confirmation_and_keeps_record(self):
        b = self.make()
        self.client.login(username="maria", password=PW)
        self.assertContains(self.client.get(reverse("booking_delete", args=[b.pk])), "Delete booking?")
        self.assertTrue(Booking.objects.filter(pk=b.pk).exists())

    def test_tutor_confirms_booking(self):
        b = self.make()
        self.client.login(username="carlo", password=PW)
        self.client.post(reverse("booking_respond", args=[b.pk]), {"action": "confirm"})
        b.refresh_from_db()
        self.assertEqual(b.status, "confirmed")

    # invalid ids
    def test_invalid_booking_id_returns_404(self):
        self.client.login(username="maria", password=PW)
        self.assertEqual(self.client.get(reverse("booking_update", args=[99999])).status_code, 404)