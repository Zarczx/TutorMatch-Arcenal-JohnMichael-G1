import os
import shutil
import tempfile
from io import BytesIO
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from django.urls import reverse

from .models import User

PW = "Tut0rMatch#2026"


class AccountFeatureTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student", first_name="Maria", last_name="Santos")
        self.tutor = User.objects.create_user("carlo", "carlo@cit.edu", PW, email_verified=True, role="tutor", tutor_status="approved", first_name="Carlo", last_name="Reyes")

    def reg(self, **over):
        data = dict(first_name="Ana", last_name="Lim", username="ana", email="ana@cit.edu", email_verified=True, role="tutor", tutor_status="approved", password1=PW, password2=PW)
        data.update(over)
        return self.client.post(reverse("register"), data)

    def test_register_hashes_password(self):
        self.assertRedirects(self.reg(), reverse("verify_email"))
        u = User.objects.get(username="ana")
        self.assertNotEqual(u.password, PW)
        self.assertTrue(u.check_password(PW))
        self.assertEqual(u.role, "tutor")

    def test_register_validation(self):
        self.assertContains(self.reg(username="maria"), "already exists")
        self.assertContains(self.reg(email="MARIA@cit.edu"), "already exists")
        self.assertEqual(self.reg(password2="different").status_code, 200)
        self.assertEqual(self.reg(email="not-an-email").status_code, 200)
        self.assertFalse(User.objects.filter(username="ana").exists())

    def test_login_by_username_and_email(self):
        for ident in ("maria", "maria@cit.edu"):
            self.client.logout()
            r = self.client.post(reverse("login"), {"username": ident, "password": PW})
            self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_invalid_login_shows_error(self):
        r = self.client.post(reverse("login"), {"username": "maria", "password": "wrong"})
        self.assertContains(r, "Invalid username or password")

    def test_login_required(self):
        for name in ("dashboard", "student_dashboard", "tutor_dashboard", "profile", "profile_edit"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse("login"), r.url)

    def test_role_dashboards(self):
        self.client.login(username="maria", password=PW)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("student_dashboard"))
        self.assertEqual(self.client.get(reverse("tutor_dashboard")).status_code, 403)
        self.client.login(username="carlo", password=PW)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("tutor_dashboard"))
        self.assertEqual(self.client.get(reverse("student_dashboard")).status_code, 403)

    def test_profile_update_own_only(self):
        self.client.login(username="maria", password=PW)
        r = self.client.post(reverse("profile_edit"), dict(first_name="Mia", last_name="Santos", email="maria@cit.edu", phone="0917", bio="Hi"))
        self.assertRedirects(r, reverse("profile"))
        self.student.refresh_from_db(); self.tutor.refresh_from_db()
        self.assertEqual(self.student.first_name, "Mia")
        self.assertEqual(self.tutor.first_name, "Carlo")
        self.assertContains(self.client.get(reverse("profile")), "Mia")

    def test_profile_email_must_be_unique(self):
        self.client.login(username="maria", password=PW)
        r = self.client.post(reverse("profile_edit"), dict(first_name="Maria", last_name="S", email="carlo@cit.edu"))
        self.assertContains(r, "already uses this email")

    def test_logout_ends_session(self):
        self.client.login(username="maria", password=PW)
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)

    def test_tutor_rate_has_a_maximum(self):
        self.client.login(username="carlo", password=PW)
        data = dict(first_name="Carlo", last_name="Reyes", email="carlo@cit.edu")
        r = self.client.post(reverse("profile_edit"), dict(data, hourly_rate="10000"))
        self.assertContains(r, "can’t be more than ₱1,000")
        self.assertRedirects(self.client.post(reverse("profile_edit"), dict(data, hourly_rate="1000")), reverse("profile"))
        self.tutor.refresh_from_db()
        self.assertEqual(self.tutor.hourly_rate, 1000)


TEMP_MEDIA = tempfile.mkdtemp()


def image_upload(name="me.png", size=(900, 600), fmt="PNG", content_type="image/png"):
    buf = BytesIO()
    Image.new("RGB", size, (30, 140, 120)).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=content_type)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ProfilePhotoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("maria", "maria@cit.edu", PW, email_verified=True, role="student", first_name="Maria", last_name="Santos")
        self.client.login(username="maria", password=PW)
        self.data = dict(first_name="Maria", last_name="Santos", email="maria@cit.edu")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def test_photo_is_cropped_to_512_square_webp_with_a_new_name(self):
        self.assertRedirects(self.client.post(reverse("profile_edit"), dict(self.data, photo=image_upload())), reverse("profile"))
        self.user.refresh_from_db()
        first = self.user.photo.name
        self.assertRegex(first, r"^profiles/\d+-[0-9a-f]{12}\.webp$")
        with Image.open(self.user.photo.path) as im:
            self.assertEqual((im.format, im.size), ("WEBP", (512, 512)))
        # A second upload gets a different name (so browsers never show the cached old one) and replaces the file.
        self.client.post(reverse("profile_edit"), dict(self.data, photo=image_upload("again.jpg", fmt="JPEG", content_type="image/jpeg")))
        self.user.refresh_from_db()
        self.assertNotEqual(self.user.photo.name, first)
        self.assertFalse(os.path.exists(os.path.join(TEMP_MEDIA, first)))

    def test_photo_shows_on_pages_other_users_see(self):
        self.client.post(reverse("profile_edit"), dict(self.data, photo=image_upload()))
        self.user.refresh_from_db()
        self.assertContains(self.client.get(reverse("profile")), self.user.photo.url)

    def test_rejects_wrong_type_and_large_files(self):
        r = self.client.post(reverse("profile_edit"), dict(self.data, photo=SimpleUploadedFile("a.gif", b"GIF89a", content_type="image/gif")))
        self.assertEqual(r.status_code, 200)
        big = SimpleUploadedFile("big.png", b"0" * (5 * 1024 * 1024 + 1), content_type="image/png")
        r = self.client.post(reverse("profile_edit"), dict(self.data, photo=big))
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.photo)

    def test_remove_photo(self):
        self.client.post(reverse("profile_edit"), dict(self.data, photo=image_upload()))
        self.client.post(reverse("profile_edit"), dict(self.data, remove_photo="on"))
        self.user.refresh_from_db()
        self.assertFalse(self.user.photo)


class SupabaseStorageTests(TestCase):
    def setUp(self):
        from tutormatch.storage import SupabaseStorage
        self.s = SupabaseStorage(url="https://abc.supabase.co/", key="k", bucket="avatars")

    def test_public_url_is_absolute(self):
        self.assertEqual(self.s.url("profiles/1-x.webp"), "https://abc.supabase.co/storage/v1/object/public/avatars/profiles/1-x.webp")

    @mock.patch("tutormatch.storage.requests")
    def test_save_uploads_and_creates_missing_bucket(self, req):
        missing = mock.Mock(status_code=404, text='{"error":"Bucket not found"}')
        ok = mock.Mock(status_code=200, text="{}")
        req.post.side_effect = [missing, mock.Mock(status_code=200, text="{}"), ok]
        name = self.s.save("profiles/1-x.webp", ContentFile(b"img", name="1-x.webp"))
        self.assertEqual(name, "profiles/1-x.webp")
        urls = [c.args[0] for c in req.post.call_args_list]
        self.assertEqual(urls, ["https://abc.supabase.co/storage/v1/object/avatars/profiles/1-x.webp",
                                "https://abc.supabase.co/storage/v1/bucket",
                                "https://abc.supabase.co/storage/v1/object/avatars/profiles/1-x.webp"])
        self.assertEqual(req.post.call_args_list[0].kwargs["headers"]["Authorization"], "Bearer k")
