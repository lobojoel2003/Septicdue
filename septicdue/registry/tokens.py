"""Signed, unguessable links for homeowner status pages."""

from django.conf import settings
from django.core import signing
from django.urls import reverse

SALT = "septicdue.homeowner-status"


def make_status_token(system_id: int) -> str:
    return signing.dumps(system_id, salt=SALT, compress=True)


def read_status_token(token: str) -> int | None:
    try:
        value = signing.loads(token, salt=SALT)
    except signing.BadSignature:
        return None
    return value if isinstance(value, int) else None


def status_path(system_id: int) -> str:
    return reverse("homeowner_status", args=[make_status_token(system_id)])


def status_url(system_id: int) -> str:
    return f"{settings.SEPTICDUE_PUBLIC_URL}{status_path(system_id)}"
