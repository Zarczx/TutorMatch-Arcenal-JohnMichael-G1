"""Fill the database with demo tutors, students, bookings, logs and reviews.

Usage: python manage.py seed_demo
Safe to run more than once. The deployed demo site runs it in build.sh so the
test accounts (student_demo, tutor_demo) and sample data always exist.
"""
from datetime import time, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, Notification, Review, SessionLog
from directory.models import AvailabilitySlot, Subject

PASSWORD = "TestPass123!"

TUTORS = [
    ("tutor_demo", "Carlo", "Reyes", 150, "BSCS 4. I like turning recursion and pointers into something you can draw.",
     ["Data Structures", "Algorithms", "Programming 2"], [(1, 13, 17), (3, 15, 18), (6, 9, 12)]),
    ("ana_lim", "Ana", "Lim", 120, "BSIT 3, dean's lister. Patient with first-years and good with proofs.",
     ["Discrete Mathematics", "Programming 1", "Data Structures"], [(2, 10, 12), (4, 13, 16)]),
    ("ben_tan", "Ben", "Tan", 100, "BSEE 3. Calculus and physics, explained with lots of examples.",
     ["Calculus", "Physics", "Statistics"], [(1, 8, 11), (5, 14, 18), (6, 13, 17)]),
    ("lea_cruz", "Lea", "Cruz", 180, "Full-stack intern. Web projects, databases and clean code.",
     ["Web Development", "Database Systems"], [(3, 9, 12), (7, 10, 14)]),
]
STUDENTS = [("student_demo", "Maria", "Santos"), ("juan_dc", "Juan", "Dela Cruz"), ("rina_g", "Rina", "Garcia")]
COMMENTS = [
    "Explained recursion with a stack of cups. It finally clicked.",
    "Very patient and came prepared with practice problems.",
    "Clear and organized. I passed my long quiz after two sessions.",
    "Good session, would book again.",
    "Helped me debug my project and understand why it broke.",
]


class Command(BaseCommand):
    help = "Create demo users and sessions (test accounts and sample data)."

    @transaction.atomic
    def handle(self, *args, **opts):
        call_command("seed_subjects")
        subjects = {s.name: s for s in Subject.objects.all()}
        tutors = []
        for username, first, last, rate, bio, subs, slots in TUTORS:
            t = self.user(username, first, last, User.Role.TUTOR, bio=bio, hourly_rate=rate, phone="0917 555 0101")
            t.teaches.set([subjects[s] for s in subs])
            for day, a, b in slots:
                AvailabilitySlot.objects.get_or_create(tutor=t, day_of_week=day, start_time=time(a),
                                                       defaults={"end_time": time(b)})
            tutors.append((t, [subjects[s] for s in subs]))
        students = [self.user(u, f, l, User.Role.STUDENT, bio="CIT-U student.") for u, f, l in STUDENTS]

        if Booking.objects.filter(student__username="student_demo").exists():
            self.seed_chat(students[0], tutors[0][0])
            self.stdout.write("Demo bookings already exist; users and slots were refreshed.")
            return
        today = timezone.localdate()
        n = 0
        for i, student in enumerate(students):
            for j, (tutor, subs) in enumerate(tutors):
                for k in range(2):
                    n += 1
                    day = today - timedelta(days=7 * (k + 1) + i + j)
                    b = Booking.objects.create(student=student, tutor=tutor, subject=subs[(i + k) % len(subs)],
                                               date=day, start_time=time(9 + (n % 8)), duration=60,
                                               status=Booking.Status.COMPLETED, notes="Review before the quiz.")
                    before = 2 + (n % 4)
                    SessionLog.objects.create(booking=b, topics_covered="Core concepts and practice problems",
                                              understanding_before=before, understanding_after=min(10, before + 2 + (n % 3)))
                    if n % 4:
                        Review.objects.create(booking=b, rating=5 if n % 3 else 4, comment=COMMENTS[n % len(COMMENTS)])
        maria, (carlo, carlo_subs) = students[0], tutors[0]
        upcoming = [(2, 14, Booking.Status.CONFIRMED, carlo, carlo_subs[0]),
                    (4, 10, Booking.Status.PENDING, tutors[1][0], tutors[1][1][0]),
                    (6, 15, Booking.Status.CONFIRMED, tutors[2][0], tutors[2][1][0])]
        for days, hour, status, tutor, subject in upcoming:
            Booking.objects.create(student=maria, tutor=tutor, subject=subject, date=today + timedelta(days=days),
                                   start_time=time(hour), status=status, notes="Can we go over last week's exercises?")
        Booking.objects.create(student=students[1], tutor=carlo, subject=carlo_subs[1], date=today + timedelta(days=3),
                               start_time=time(16), status=Booking.Status.PENDING, notes="Big-O and sorting, please.")
        Notification.objects.create(user=maria, title="Session confirmed",
                                    body=f"{carlo.full_name} confirmed your {carlo_subs[0].name} session.", link="/bookings/")
        Notification.objects.create(user=carlo, title="New session request",
                                    body=f"{students[1].full_name} asked for {carlo_subs[1].name}.", link="/bookings/")
        self.seed_chat(maria, carlo)
        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready. Log in as student_demo or tutor_demo with password {PASSWORD}"))

    def seed_chat(self, student, tutor):
        """A short demo conversation between the two test accounts, added once."""
        from chat.models import Conversation, Message
        for b in Booking.objects.filter(status__in=[Booking.Status.CONFIRMED, Booking.Status.COMPLETED]):
            Conversation.objects.get_or_create(student_id=b.student_id, tutor_id=b.tutor_id)
        conv = Conversation.objects.filter(student=student, tutor=tutor).first()
        if not conv or conv.messages.exists():
            return
        now = timezone.now()
        lines = [(student, "Hi Carlo! For Thursday, can we focus on recursion? I keep getting lost in the base case.", 26 * 60),
                 (tutor, "Sure. Bring one problem you got stuck on and we’ll trace it on paper together.", 25 * 60),
                 (tutor, "This visualizer helps too: https://pythontutor.com", 25 * 60 - 2),
                 (student, "Perfect, thank you! See you at the library.", 40)]
        for sender, body, minutes_ago in lines:
            m = Message.objects.create(conversation=conv, sender=sender, body=body, emailed=True)
            Message.objects.filter(pk=m.pk).update(created_at=now - timedelta(minutes=minutes_ago))
        conv.last_message_at = now - timedelta(minutes=40)
        conv.student_read_at = conv.tutor_read_at = now - timedelta(minutes=30)
        conv.save(update_fields=["last_message_at", "student_read_at", "tutor_read_at"])

    def user(self, username, first, last, role, **extra):
        u, created = User.objects.get_or_create(
            username=username,
            defaults=dict(email=f"{username}@cit.edu", first_name=first, last_name=last, role=role,
                          email_verified=True, **extra))
        if role == User.Role.TUTOR and u.tutor_status != User.TutorStatus.APPROVED:  # demo tutors are pre-approved
            u.tutor_status = User.TutorStatus.APPROVED
            u.save(update_fields=["tutor_status"])
        if created:
            u.set_password(PASSWORD)
            u.save()
        elif not u.email_verified:  # demo accounts never need to confirm an email
            u.email_verified = True
            u.save(update_fields=["email_verified"])
        return u
