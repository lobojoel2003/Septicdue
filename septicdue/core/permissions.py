"""Access rules: county staff run the program, providers submit visits."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def is_county(user) -> bool:
    return bool(user.is_authenticated and user.is_active and getattr(user, "is_county", False))


def is_provider(user) -> bool:
    return bool(
        user.is_authenticated and user.is_active and getattr(user, "is_provider_user", False)
    )


def county_required(view):
    """Only signed-in county staff (or superusers) may use this view."""

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not is_county(request.user):
            raise PermissionDenied("County staff only.")
        return view(request, *args, **kwargs)

    return wrapped


def provider_required(view):
    """Only signed-in users of an active service provider may use this view."""

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not is_provider(request.user):
            raise PermissionDenied("Service provider accounts only.")
        return view(request, *args, **kwargs)

    return wrapped
