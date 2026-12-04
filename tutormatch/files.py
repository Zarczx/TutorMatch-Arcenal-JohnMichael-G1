"""Helpers for private uploads: checking images and handing files only to people allowed to see them."""
import mimetypes
import uuid
from io import BytesIO

from django import forms
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.http import FileResponse, Http404, HttpResponseRedirect
from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_IMAGE_BYTES = 5 * 1024 * 1024


def clean_image(upload, prefix, max_side=1800, max_bytes=MAX_IMAGE_BYTES):
    """Accept JPG, PNG or WebP up to 5 MB, then re-encode as WebP (drops EXIF data such as location)."""
    if upload.size > max_bytes:
        raise forms.ValidationError(f"Images must be {max_bytes // (1024 * 1024)} MB or smaller.")
    if getattr(upload, "content_type", None) not in IMAGE_TYPES:
        raise forms.ValidationError("Images must be JPG, PNG or WebP.")
    try:
        img = Image.open(upload)
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise forms.ValidationError("Images must be JPG, PNG or WebP.")
        img = ImageOps.exif_transpose(img)
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise forms.ValidationError("This file isn’t a readable image. Try a different JPG, PNG or WebP.")
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
    img.thumbnail((max_side, max_side), Image.LANCZOS)
    out = BytesIO()
    img.save(out, "WEBP", quality=82, method=6)
    return InMemoryUploadedFile(out, "file", f"{prefix}-{uuid.uuid4().hex}.webp", "image/webp", out.tell(), None)


def serve_private(fieldfile):
    """Send a private file to a viewer the calling view has already checked."""
    if not fieldfile:
        raise Http404
    storage = fieldfile.storage
    if hasattr(storage, "signed_url"):
        return HttpResponseRedirect(storage.signed_url(fieldfile.name))
    try:
        handle = storage.open(fieldfile.name, "rb")
    except FileNotFoundError:
        raise Http404
    response = FileResponse(handle, content_type=mimetypes.guess_type(fieldfile.name)[0] or "application/octet-stream")
    response["Cache-Control"] = "private, max-age=300"
    response["X-Content-Type-Options"] = "nosniff"
    return response
