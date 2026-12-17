"""Normalize phone photos: upright, reasonably sized, metadata stripped."""

import io
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps


def normalize_photo(upload) -> ContentFile:
    upload.seek(0)
    with Image.open(upload) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        limit = settings.SEPTICDUE_PHOTO_MAX_PIXELS
        img.thumbnail((limit, limit))
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85, optimize=True)
    stem = Path(getattr(upload, "name", "photo")).stem[:40] or "photo"
    return ContentFile(buffer.getvalue(), name=f"{stem}.jpg")
