"""Tests for availability, tutor search filters and the public tutor profile (SDD F-03, F-04)."""
from datetime import time

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from .models import AvailabilitySlot, Subject

PW = "Tut0rMatch#2026"


class AvailabilityTests(TestCase):
    def setUp(self):
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Carlo")
        self.tutor2 = User.objects.create_user("ana", "ana@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Ana")
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student", first_name="Maria")

    def add(self, **over):
        data = dict(day_of_week=1, start_time="13:00", end_time="15:00")
        data.update(over)
        return self.client.post(reverse("availability"), data)

    def test_tutor_adds_slot(self):
        self.client.login(username="carlo", password=PW)
        self.assertRedirects(self.add(), reverse("availability"))
        self.assertEqual(self.tutor.slots.get().end_time, time(15))

    def test_end_must_be_after_start(self):
        self.client.login(username="carlo", password=PW)
        self.assertContains(self.add(end_time="12:00"), "must be after the start time")
        self.assertFalse(AvailabilitySlot.objects.exists())

    def test_overlapping_slot_rejected(self):
        self.client.login(username="carlo", password=PW)
        self.add()
        self.assertContains(self.add(start_time="14:00", end_time="16:00"), "overlaps")
        self.assertEqual(AvailabilitySlot.objects.count(), 1)

    def test_database_constraints(self):
        AvailabilitySlot.objects.create(tutor=self.tutor, day_of_week=1, start_time=time(9), end_time=time(10))
        with self.assertRaises(IntegrityError), transaction.atomic():
            AvailabilitySlot.objects.create(tutor=self.tutor, day_of_week=1, start_time=time(9), end_time=time(11))
        with self.assertRaises(IntegrityError), transaction.atomic():
            AvailabilitySlot.objects.create(tutor=self.tutor, day_of_week=8, start_time=time(9), end_time=time(10))
        with self.assertRaises(IntegrityError), transaction.atomic():
            AvailabilitySlot.objects.create(tutor=self.tutor, day_of_week=2, start_time=time(11), end_time=time(10))

    def test_cannot_delete_another_tutors_slot(self):
        slot = AvailabilitySlot.objects.create(tutor=self.tutor2, day_of_week=1, start_time=time(9), end_time=time(10))
        self.client.login(username="carlo", password=PW)
        self.assertEqual(self.client.post(reverse("availability_delete", args=[slot.pk])).status_code, 404)
        self.assertTrue(AvailabilitySlot.objects.filter(pk=slot.pk).exists())

    def test_students_cannot_manage_availability(self):
        self.client.login(username="maria", password=PW)
        self.assertEqual(self.client.get(reverse("availability")).status_code, 403)


class SearchTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student")
        self.cheap = User.objects.create_user("ben", "ben@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Ben", hourly_rate=100)
        self.pricey = User.objects.create_user("lea", "lea@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Lea", hourly_rate=200)
        math = Subject.objects.create(name="Math")
        math.tutors.add(self.cheap, self.pricey)
        AvailabilitySlot.objects.create(tutor=self.pricey, day_of_week=6, start_time=time(9), end_time=time(12))
        self.client.login(username="maria", password=PW)

    def names(self, **params):
        return [t.first_name for t in self.client.get(reverse("tutor_list"), params).context["tutors"]]

    def test_filter_by_max_rate(self):
        self.assertEqual(self.names(max_rate="150"), ["Ben"])

    def test_filter_by_available_day(self):
        self.assertEqual(self.names(day="6"), ["Lea"])

    def test_sort_by_lowest_rate(self):
        self.assertEqual(self.names(sort="rate"), ["Ben", "Lea"])

    def test_bad_filter_values_are_ignored(self):
        self.assertEqual(sorted(self.names(max_rate="abc", day="99", min_rating="x")), ["Ben", "Lea"])

    def test_public_profile(self):
        r = self.client.get(reverse("tutor_detail", args=[self.pricey.pk]))
        self.assertContains(r, "Lea")
        self.assertContains(r, "Book a session")
        self.assertEqual(self.client.get(reverse("tutor_detail", args=[self.student.pk])).status_code, 404)


class LandingTests(TestCase):
    def test_landing_has_no_emoji(self):
        import re
        r = self.client.get(reverse("landing"))
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(re.search("[\U0001F300-\U0001FAFF☀-➿]", r.content.decode()))
