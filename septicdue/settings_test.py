"""Settings for the automated test suite."""

import os
import tempfile

os.environ.setdefault("SEPTICDUE_SECRET_KEY", "insecure-test-key-not-for-production")
os.environ.setdefault("SEPTICDUE_HTTPS", "0")

from septicdue.settings import *  # noqa: F403
from septicdue.settings import STORAGES

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
SEPTICDUE_SMS_BACKEND = "septicdue.notify.sms.LocmemBackend"
SEPTICDUE_SMS_INBOUND_SECRET = "test-inbound-secret"
SEPTICDUE_PUBLIC_URL = "https://septic.example.gov"
MEDIA_ROOT = tempfile.mkdtemp(prefix="septicdue-test-media-")
STATIC_ROOT = tempfile.mkdtemp(prefix="septicdue-test-static-")
STORAGES = {
    **STORAGES,
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
ALLOWED_HOSTS = ["testserver", "localhost"]
