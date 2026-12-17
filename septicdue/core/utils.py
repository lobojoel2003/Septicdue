"""Date, phone and text helpers shared across apps."""

import calendar
import re
from datetime import date

from django.utils import timezone


def today() -> date:
    """The current date in the county's time zone."""
    return timezone.localdate()


def add_months(start: date, months: int) -> date:
    """Add calendar months, clamping to the last day of shorter months.

    ``add_months(date(2026, 1, 31), 1)`` is ``date(2026, 2, 28)``.
    """
    index = start.month - 1 + months
    year = start.year + index // 12
    month = index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


_NON_DIGITS = re.compile(r"\D+")


def normalize_phone(raw: str | None, default_country_code: str = "1") -> str | None:
    """Return an E.164 phone number such as ``+15085550100``, or ``None``.

    Ten-digit numbers are treated as North American numbers.
    """
    if not raw:
        return None
    raw = raw.strip()
    digits = _NON_DIGITS.sub("", raw)
    if raw.startswith("+"):
        return f"+{digits}" if 8 <= len(digits) <= 15 else None
    if len(digits) == 10:
        return f"+{default_country_code}{digits}"
    if len(digits) == 11 and digits.startswith(default_country_code):
        return f"+{digits}"
    return None


def days_phrase(days: int) -> str:
    """Plain-language distance to a date from a signed day count."""
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    if days == -1:
        return "yesterday"
    if days > 0:
        return f"in {days} days"
    return f"{-days} days ago"


def join_words(words: list[str]) -> str:
    """``["a", "b", "c"]`` -> ``"a, b and c"``."""
    words = [w for w in words if w]
    if len(words) <= 1:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def safe_next(request, fallback: str) -> str:
    """The ``next`` parameter if it points back to this site, else ``fallback``."""
    from django.utils.http import url_has_allowed_host_and_scheme

    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return fallback
