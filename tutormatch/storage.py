"""Profile photos in Supabase Storage.

Render's free plan wipes the server's disk on every deploy and whenever the service sleeps, so files saved
to MEDIA_ROOT disappear. This storage keeps uploads in a public Supabase Storage bucket instead and returns
the bucket's full public URL. It talks to the Storage REST API directly, so no extra SDK is needed.
"""
from urllib.parse import quote

import requests
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class SupabaseStorage(Storage):
    def __init__(self, url=None, key=None, bucket=None, timeout=20):
        from django.conf import settings
        self.base = (url or settings.SUPABASE_URL).rstrip("/")
        self.key = key or settings.SUPABASE_SERVICE_KEY
        self.bucket = bucket or settings.SUPABASE_BUCKET
        self.timeout = timeout

    # --- helpers ---
    def _headers(self, **extra):
        return {"Authorization": f"Bearer {self.key}", "apikey": self.key, **extra}

    def _object_url(self, name):
        return f"{self.base}/storage/v1/object/{self.bucket}/{quote(name)}"

    def _create_bucket(self):
        r = requests.post(f"{self.base}/storage/v1/bucket", headers=self._headers(),
                          json={"id": self.bucket, "name": self.bucket, "public": True}, timeout=self.timeout)
        if r.status_code not in (200, 201, 409) and "already exists" not in r.text:
            r.raise_for_status()

    def _upload(self, name, data, content_type):
        return requests.post(self._object_url(name), data=data, timeout=self.timeout,
                             headers=self._headers(**{"Content-Type": content_type, "x-upsert": "true",
                                                      "Cache-Control": "max-age=31536000"}))

    # --- Storage API ---
    def _save(self, name, content):
        content.seek(0)
        data = content.read()
        content_type = getattr(content, "content_type", None) or "application/octet-stream"
        r = self._upload(name, data, content_type)
        if r.status_code in (400, 404) and "not found" in r.text.lower():
            self._create_bucket()  # first upload on a fresh project: make the public bucket, then retry
            r = self._upload(name, data, content_type)
        r.raise_for_status()
        return name

    def _open(self, name, mode="rb"):
        r = requests.get(self.url(name), timeout=self.timeout)
        r.raise_for_status()
        return ContentFile(r.content, name=name)

    def delete(self, name):
        if name:
            requests.delete(f"{self.base}/storage/v1/object/{self.bucket}", headers=self._headers(),
                            json={"prefixes": [name]}, timeout=self.timeout)

    def exists(self, name):
        return False  # every upload gets a unique name, so there is nothing to collide with

    def url(self, name):
        return f"{self.base}/storage/v1/object/public/{self.bucket}/{quote(name)}"

    def size(self, name):
        r = requests.head(self.url(name), timeout=self.timeout)
        return int(r.headers.get("Content-Length", 0))


@deconstructible
class PrivateSupabaseStorage(SupabaseStorage):
    """Private uploads (report screenshots, proof of grades, chat images) in a private bucket.

    Nothing in this bucket has a public URL. Pages link to a Django view that checks who is asking and then
    redirects to a signed URL that expires after a few minutes (see tutormatch/files.py).
    """

    def __init__(self, url=None, key=None, bucket=None, timeout=20):
        from django.conf import settings
        super().__init__(url, key, bucket or settings.SUPABASE_PRIVATE_BUCKET, timeout)

    def _create_bucket(self):
        r = requests.post(f"{self.base}/storage/v1/bucket", headers=self._headers(),
                          json={"id": self.bucket, "name": self.bucket, "public": False}, timeout=self.timeout)
        if r.status_code not in (200, 201, 409) and "already exists" not in r.text:
            r.raise_for_status()

    def _open(self, name, mode="rb"):
        r = requests.get(self._object_url(name), headers=self._headers(), timeout=self.timeout)
        r.raise_for_status()
        return ContentFile(r.content, name=name)

    def size(self, name):
        r = requests.head(self._object_url(name), headers=self._headers(), timeout=self.timeout)
        return int(r.headers.get("Content-Length", 0))

    def url(self, name):
        return self.signed_url(name)

    def signed_url(self, name, expires=300):
        r = requests.post(f"{self.base}/storage/v1/object/sign/{self.bucket}/{quote(name)}", headers=self._headers(),
                          json={"expiresIn": expires}, timeout=self.timeout)
        r.raise_for_status()
        return f"{self.base}/storage/v1{r.json()['signedURL']}"


def private_storage():
    """Callable for FileField(storage=...): the "private" entry of settings.STORAGES."""
    from django.core.files.storage import storages
    return storages["private"]
