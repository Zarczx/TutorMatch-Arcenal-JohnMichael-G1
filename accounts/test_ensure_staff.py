import os
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from accounts.models import User

ENV = {"DJANGO_SUPERUSER_USERNAME": "boss", "DJANGO_SUPERUSER_EMAIL": "boss@gmail.com",
       "DJANGO_SUPERUSER_PASSWORD": "Str0ng-Pass-2026"}


class EnsureStaffTests(TestCase):
    def run_cmd(self, env=ENV):
        with mock.patch.dict(os.environ, env, clear=False):
            call_command("ensure_staff", stdout=open(os.devnull, "w"))

    def test_creates_account(self):
        self.run_cmd()
        u = User.objects.get(username="boss")
        self.assertTrue(u.is_staff and u.is_superuser and u.email_verified)
        self.assertTrue(self.client.login(username="boss", password=ENV["DJANGO_SUPERUSER_PASSWORD"]))
        self.assertEqual(self.client.get("/staff/").status_code, 200)

    def test_promotes_existing_account_and_sets_password(self):
        User.objects.create_user("Boss", "boss@cit.edu", "old-password-1", role="student")
        self.run_cmd()
        self.assertEqual(User.objects.filter(username__iexact="boss").count(), 1)
        u = User.objects.get(username="Boss")
        self.assertTrue(u.is_staff and u.is_superuser)
        self.assertEqual(u.email, "boss@cit.edu")  # an existing email is kept
        self.assertTrue(u.check_password(ENV["DJANGO_SUPERUSER_PASSWORD"]))
        self.run_cmd()  # running again is harmless
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 1)

    def test_does_nothing_without_env(self):
        self.run_cmd({"DJANGO_SUPERUSER_USERNAME": "", "DJANGO_SUPERUSER_PASSWORD": ""})
        self.assertFalse(User.objects.exists())
