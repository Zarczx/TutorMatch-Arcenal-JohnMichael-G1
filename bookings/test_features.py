"""Tests for session logs, reviews, notifications and reports (SDD F-06 to F-09)."""
from datetime import time, timedelta

from django.core import mail
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from directory.models import AvailabilitySlot, Subject

from .models import Booking, Notification, Review, SessionLog

PW = "Tut0rMatch#2026"


class FeatureBase(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student", first_name="Maria", last_name="Santos")
        self.other = User.objects.create_user("juan", "juan@cit.edu", PW, email_verified=True, role="student", first_name="Juan", last_name="Cruz")
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Carlo", last_name="Reyes")
        self.tutor2 = User.objects.create_user("ana", "ana@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Ana", last_name="Lim")
        self.math = Subject.objects.create(name="Math")
        self.math.tutors.add(self.tutor, self.tutor2)

    def make(self, status="completed", days=-2, **over):
        f = dict(student=self.student, tutor=self.tutor, subject=self.math,
                 date=timezone.localdate() + timedelta(days=days), start_time=time(10), status=status)
        f.update(over)
        return Booking.objects.create(**f)

    def login(self, username):
        self.client.login(username=username, password=PW)


class SessionLogTests(FeatureBase):
    def post_log(self, b, **over):
        data = dict(topics_covered="Stacks and queues", understanding_before=3, understanding_after=8)
        data.update(over)
        return self.client.post(reverse("session_log", args=[b.pk]), data)

    def test_tutor_logs_completed_session_and_student_is_notified(self):
        b = self.make()
        self.login("carlo")
        self.assertRedirects(self.post_log(b), reverse("booking_list"))
        log = SessionLog.objects.get(booking=b)
        self.assertEqual((log.understanding_before, log.understanding_after, log.gain), (3, 8, 5))
        self.assertTrue(Notification.objects.filter(user=self.student, title="Your progress was logged").exists())

    def test_cannot_log_session_that_is_not_completed(self):
        b = self.make(status="confirmed", days=2)
        self.login("carlo")
        self.post_log(b)
        self.assertFalse(SessionLog.objects.exists())

    def test_understanding_must_be_1_to_10(self):
        b = self.make()
        self.login("carlo")
        self.assertEqual(self.post_log(b, understanding_after=11).status_code, 200)
        self.assertEqual(self.post_log(b, understanding_before=0).status_code, 200)
        self.assertFalse(SessionLog.objects.exists())

    def test_database_rejects_out_of_range_understanding(self):
        b = self.make()
        with self.assertRaises(IntegrityError), transaction.atomic():
            SessionLog.objects.create(booking=b, topics_covered="x", understanding_before=0, understanding_after=5)

    def test_only_one_log_per_booking(self):
        b = self.make()
        self.login("carlo")
        self.post_log(b)
        self.post_log(b, topics_covered="Again")
        self.assertEqual(SessionLog.objects.count(), 1)

    def test_other_tutor_and_students_cannot_log(self):
        b = self.make()
        self.login("ana")
        self.assertEqual(self.post_log(b).status_code, 404)
        self.login("maria")
        self.assertEqual(self.post_log(b).status_code, 403)
        self.assertFalse(SessionLog.objects.exists())

    def test_completing_a_session_opens_the_log_form(self):
        b = self.make(status="confirmed", days=0, start_time=time(0, 0))
        self.login("carlo")
        r = self.client.post(reverse("booking_complete", args=[b.pk]))
        self.assertRedirects(r, reverse("session_log", args=[b.pk]))
        self.assertTrue(Notification.objects.filter(user=self.student, title="How was your session?").exists())


class ReviewTests(FeatureBase):
    def post_review(self, b, **over):
        data = dict(rating=5, comment="  Very clear  ")
        data.update(over)
        return self.client.post(reverse("review_create", args=[b.pk]), data)

    def test_student_reviews_completed_session(self):
        b = self.make()
        self.login("maria")
        self.assertRedirects(self.post_review(b), reverse("booking_list"))
        r = Review.objects.get(booking=b)
        self.assertEqual((r.rating, r.comment), (5, "Very clear"))
        self.assertTrue(Notification.objects.filter(user=self.tutor, title="You received a review").exists())

    def test_cannot_review_unfinished_session(self):
        b = self.make(status="confirmed", days=2)
        self.login("maria")
        self.post_review(b)
        self.assertFalse(Review.objects.exists())

    def test_rating_must_be_1_to_5(self):
        b = self.make()
        self.login("maria")
        self.assertEqual(self.post_review(b, rating=6).status_code, 200)
        self.assertEqual(self.post_review(b, rating=0).status_code, 200)
        self.assertFalse(Review.objects.exists())

    def test_database_rejects_out_of_range_rating(self):
        b = self.make()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(booking=b, rating=9)

    def test_only_one_review_per_booking(self):
        b = self.make()
        self.login("maria")
        self.post_review(b)
        self.post_review(b, rating=1)
        self.assertEqual(Review.objects.get().rating, 5)

    def test_cannot_review_another_students_booking(self):
        b = self.make()
        self.login("juan")
        self.assertEqual(self.post_review(b).status_code, 404)
        self.login("carlo")
        self.assertEqual(self.post_review(b).status_code, 403)

    def test_average_rating_shows_in_directory_and_sorts_first(self):
        Review.objects.create(booking=self.make(), rating=4)
        Review.objects.create(booking=self.make(start_time=time(13)), rating=5)
        self.login("maria")
        r = self.client.get(reverse("tutor_list"))
        tutors = list(r.context["tutors"])
        self.assertEqual(tutors[0], self.tutor)
        self.assertEqual(round(tutors[0].avg_rating, 1), 4.5)
        self.assertEqual(tutors[0].review_count, 2)
        self.assertContains(r, "4.5")


class NotificationTests(FeatureBase):
    def test_booking_request_notifies_tutor_by_app_and_email(self):
        self.login("maria")
        day = timezone.localdate() + timedelta(days=3)
        self.client.post(reverse("booking_create", args=[self.tutor.pk]),
                         dict(subject=self.math.pk, date=day.isoformat(), start_time="10:00", duration=60, accept_policy="on"))
        self.assertTrue(Notification.objects.filter(user=self.tutor, title="New session request", is_read=False).exists())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["carlo@cit.edu"])

    def test_confirm_and_decline_notify_student(self):
        b1, b2 = self.make(status="pending", days=3), self.make(status="pending", days=4)
        self.login("carlo")
        self.client.post(reverse("booking_respond", args=[b1.pk]), {"action": "confirm"})
        self.client.post(reverse("booking_respond", args=[b2.pk]), {"action": "decline"})
        titles = set(Notification.objects.filter(user=self.student).values_list("title", flat=True))
        self.assertEqual(titles, {"Session confirmed", "Session declined"})

    def test_cancel_notifies_tutor(self):
        b = self.make(status="confirmed", days=3)
        self.login("maria")
        self.client.post(reverse("booking_cancel", args=[b.pk]))
        self.assertTrue(Notification.objects.filter(user=self.tutor, title="Session cancelled").exists())

    def test_unread_badge_and_mark_all_read(self):
        Notification.objects.create(user=self.student, title="Hello")
        self.login("maria")
        self.assertEqual(self.client.get(reverse("notifications")).context["unread_count"], 1)
        self.client.post(reverse("notifications_read_all"))
        self.assertFalse(Notification.objects.filter(user=self.student, is_read=False).exists())

    def test_cannot_open_someone_elses_notification(self):
        n = Notification.objects.create(user=self.tutor, title="Private")
        self.login("maria")
        self.assertEqual(self.client.get(reverse("notification_open", args=[n.pk])).status_code, 404)

    def test_opening_notification_marks_read_and_ignores_outside_links(self):
        n = Notification.objects.create(user=self.student, title="x", link="https://evil.example")
        self.login("maria")
        r = self.client.get(reverse("notification_open", args=[n.pk]))
        self.assertRedirects(r, reverse("notifications"))
        n.refresh_from_db()
        self.assertTrue(n.is_read)


class ReportTests(FeatureBase):
    def test_student_progress_report(self):
        SessionLog.objects.create(booking=self.make(), topics_covered="a", understanding_before=2, understanding_after=6)
        SessionLog.objects.create(booking=self.make(start_time=time(14)), topics_covered="b", understanding_before=5, understanding_after=7)
        self.login("maria")
        r = self.client.get(reverse("progress"))
        self.assertEqual(r.context["avg_gain"], 3.0)
        self.assertEqual(r.context["by_subject"][0]["n"], 2)
        self.assertEqual(self.client.get(reverse("student_dashboard")).status_code, 200)

    def test_progress_charts_sort_by_gain_and_show_empty_state(self):
        self.login("maria")
        r = self.client.get(reverse("progress"))
        self.assertContains(r, "Your chart starts after your first session")
        self.assertNotContains(r, "progress-data")
        SessionLog.objects.create(booking=self.make(), topics_covered="a", understanding_before=5, understanding_after=6)
        physics = Subject.objects.create(name="Physics")
        SessionLog.objects.create(booking=self.make(subject=physics, start_time=time(14)), topics_covered="b",
                                  understanding_before=2, understanding_after=8)
        r = self.client.get(reverse("progress"))
        self.assertEqual([s["name"] for s in r.context["by_subject"]], ["Physics", "Math"])
        self.assertContains(r, 'id="progress-data"')
        self.assertContains(r, "--b:50.0%;--a:60.0%")
        self.assertEqual(r.context["timeline"][0]["after"], 6)

    def test_tutor_performance_on_dashboard(self):
        b = self.make()
        Review.objects.create(booking=b, rating=4)
        SessionLog.objects.create(booking=b, topics_covered="a", understanding_before=3, understanding_after=7)
        self.login("carlo")
        r = self.client.get(reverse("tutor_dashboard"))
        self.assertEqual(r.context["rating"], {"avg": 4.0, "count": 1})
        self.assertEqual(r.context["avg_gain"], 4.0)
        self.assertEqual(r.context["per_subject"][0]["n"], 1)

    def test_progress_page_is_for_students_only(self):
        self.login("carlo")
        self.assertEqual(self.client.get(reverse("progress")).status_code, 403)


class AvailabilityBookingTests(FeatureBase):
    def test_booking_must_fit_tutor_availability_when_set(self):
        day = timezone.localdate() + timedelta(days=7)
        AvailabilitySlot.objects.create(tutor=self.tutor, day_of_week=day.isoweekday(), start_time=time(13), end_time=time(16))
        self.login("maria")
        url = reverse("booking_create", args=[self.tutor.pk])
        data = dict(subject=self.math.pk, date=day.isoformat(), duration=60, accept_policy="on")
        self.assertContains(self.client.post(url, dict(data, start_time="10:00")), "outside the tutor’s weekly availability")
        self.assertContains(self.client.post(url, dict(data, start_time="15:30")), "outside the tutor’s weekly availability")
        self.assertRedirects(self.client.post(url, dict(data, start_time="14:00")), reverse("booking_list"))
        self.assertEqual(Booking.objects.count(), 1)


class TopRatedTutorTests(FeatureBase):
    def test_unrated_tutors_are_listed_last(self):
        newcomer = User.objects.create_user("abi", "abi@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Abigail", last_name="Larawan")
        self.math.tutors.add(newcomer)
        Review.objects.create(booking=self.make(tutor=self.tutor2), rating=5)
        Review.objects.create(booking=self.make(), rating=3)
        self.login("maria")
        names = [t.username for t in self.client.get(reverse("student_dashboard")).context["top_tutors"]]
        self.assertEqual(names, ["ana", "carlo", "abi"])


class PhoneNavigationTests(FeatureBase):
    def test_student_gets_bottom_tabs_and_account_menu(self):
        self.login("maria")
        r = self.client.get(reverse("student_dashboard"))
        self.assertContains(r, 'class="tabbar"')
        self.assertContains(r, "<span>Progress</span>", html=False)
        self.assertContains(r, "data-mmenu-btn")
        self.assertNotContains(r, "<span>Hours</span>", html=False)

    def test_tutor_tabs_show_hours_and_public_profile_in_menu(self):
        self.login("carlo")
        r = self.client.get(reverse("tutor_dashboard"))
        self.assertContains(r, "<span>Hours</span>", html=False)
        self.assertContains(r, reverse("tutor_detail", args=[self.tutor.pk]))


class WengVoiceTests(FeatureBase):
    def test_every_tour_line_has_a_recorded_clip(self):
        import importlib.util
        from django.conf import settings
        spec = importlib.util.spec_from_file_location("weng_voice", settings.BASE_DIR / "scripts" / "weng_voice.py")
        weng_voice = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(weng_voice)
        lines = weng_voice.lines()
        self.assertGreater(len(lines), 50)
        missing = [text for clip, text in lines if not (weng_voice.AUDIO / f"{clip}.mp3").exists()]
        self.assertEqual(missing, [], "Record these lines again: python scripts/weng_voice.py")

    def test_pages_tell_weng_where_the_clips_are(self):
        r = self.client.get(reverse("landing"))
        self.assertContains(r, 'data-voice="/static/audio/weng/"')

    def test_full_tour_is_only_offered_when_logged_in(self):
        r = self.client.get(reverse("landing"))
        self.assertNotContains(r, 'data-weng-action="full"')
        self.assertContains(r, "data-weng-faq")
        self.assertNotContains(r, "data-weng-q")
        self.login("maria")
        self.assertContains(self.client.get(reverse("student_dashboard")), 'data-weng-action="full"')

    def test_landing_has_only_the_owl_and_no_full_tour(self):
        self.login("maria")
        r = self.client.get(reverse("landing"))
        self.assertNotContains(r, 'data-weng-action="full"')
        self.assertNotContains(r, "hcard")
        self.assertContains(r, 'class="owl"')
